#!/usr/bin/env python3
"""
evaluate.py — Single experiment evaluator for IC DSE AutoResearch

Reads config.json → runs simulation (iverilog) → runs synthesis (yosys)
→ outputs JSON with pass/fail + PPA metrics.

Usage:
    python3 scripts/evaluate.py              # uses config.json
    python3 scripts/evaluate.py -c alt.json  # uses alt.json

Output (stdout, single JSON line):
    {"pass":true, "cells":456, "levels":12, "mults":8, "dffs":73, "config":{...}}
    {"pass":false, "reason":"simulation failed", "config":{...}}
"""

import json
import subprocess
import re
import sys
import os
import argparse

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_config(path):
    with open(path) as f:
        return json.load(f)


def validate_config(cfg):
    """Check parameter ranges. Returns (ok, reason)."""
    rules = {
        "arch":    [0, 1],
        "taps":    [4, 8, 12, 16],
        "dw":      range(4, 33),
        "cw":      range(4, 33),
        "ow":      range(8, 65),
        "symm":    [0, 1],
        "reg_in":  [0, 1],
        "reg_out": [0, 1],
    }
    for key, valid in rules.items():
        if key not in cfg:
            return False, f"missing parameter: {key}"
        if cfg[key] not in valid:
            return False, f"{key}={cfg[key]} out of range"
    # Output width must be >= input + coeff width
    min_ow = cfg["dw"] + cfg["cw"]
    if cfg["ow"] < min_ow:
        return False, f"ow={cfg['ow']} too small (need >= {min_ow} for dw+cw)"
    return True, ""


def run_simulation(cfg):
    """Run Icarus Verilog simulation. Returns (pass: bool, output: str)."""
    # Build parameter flags
    params = []
    param_map = {
        "arch": "ARCH", "taps": "TAPS", "dw": "DW", "cw": "CW",
        "ow": "OW", "symm": "SYMM", "reg_in": "REG_IN", "reg_out": "REG_OUT"
    }
    for json_key, vlog_key in param_map.items():
        params.extend(["-P", f"tb_fir.{vlog_key}={cfg[json_key]}"])

    build_dir = os.path.join(PROJECT_ROOT, "build")
    os.makedirs(build_dir, exist_ok=True)

    # Compile
    compile_cmd = [
        "iverilog", "-g2005", "-Wall",
        "-o", os.path.join(build_dir, "sim"),
    ] + params + [
        os.path.join(PROJECT_ROOT, "rtl", "fir_filter.v"),
        os.path.join(PROJECT_ROOT, "tb", "tb_fir.v"),
    ]

    result = subprocess.run(compile_cmd, capture_output=True, text=True, timeout=30)
    if result.returncode != 0:
        return False, f"compile error: {result.stderr[:500]}"

    # Run simulation
    sim_cmd = ["vvp", os.path.join(build_dir, "sim")]
    result = subprocess.run(sim_cmd, capture_output=True, text=True, timeout=60)

    output = result.stdout
    if "PASS" in output:
        return True, output
    else:
        return False, output[:500]


def run_synthesis(cfg):
    """Run Yosys synthesis. Returns dict with metrics."""
    chparam_args = " ".join(
        f"-set {k.upper()} {cfg[k]}"
        for k in ["arch", "taps", "dw", "cw", "ow", "symm", "reg_in", "reg_out"]
    )

    lib_path = os.path.join(PROJECT_ROOT, "lib", "simple_stdcell.lib")

    # Three-phase synthesis:
    #   Phase 1: pre-techmap stat (high-level cell types)
    #   Phase 2: ABC with print_stats (gate-level + logic depth)
    #   Phase 3: Liberty-mapped stat (real area + cell breakdown for power)
    yosys_script = f"""
read_verilog {os.path.join(PROJECT_ROOT, "rtl", "fir_filter.v")}
chparam {chparam_args} fir_filter
hierarchy -top fir_filter
proc; opt; memory; opt
log ===PRE_TECHMAP_STAT_BEGIN===
stat
log ===PRE_TECHMAP_STAT_END===
techmap; opt
dfflibmap -liberty {lib_path}
abc -liberty {lib_path} -script +strash;scorr;dc2;dretime;strash;&get,-n;&dch,-f;&nf;&put;print_stats
log ===POST_ABC_STAT_BEGIN===
stat -liberty {lib_path}
log ===POST_ABC_STAT_END===
"""
    script_path = os.path.join(PROJECT_ROOT, "build", "synth.ys")
    with open(script_path, "w") as f:
        f.write(yosys_script)

    result = subprocess.run(
        ["yosys", "-Q", "-s", script_path],
        capture_output=True, text=True, timeout=300
    )

    if result.returncode != 0:
        # Fallback: simpler synthesis if above fails (dfflibmap issues)
        return run_synthesis_simple(cfg, chparam_args)

    return parse_yosys_output(result.stdout)


def run_synthesis_simple(cfg, chparam_args):
    """Fallback synthesis without Liberty."""
    lib_path = os.path.join(PROJECT_ROOT, "lib", "simple_stdcell.lib")
    yosys_script = f"""
read_verilog {os.path.join(PROJECT_ROOT, "rtl", "fir_filter.v")}
chparam {chparam_args} fir_filter
log ===PRE_TECHMAP_STAT_BEGIN===
synth -top fir_filter -noabc
stat
log ===PRE_TECHMAP_STAT_END===
synth -top fir_filter -flatten
dfflibmap -liberty {lib_path}
abc -liberty {lib_path} -script +strash;scorr;dc2;dretime;strash;&get,-n;&dch,-f;&nf;&put;print_stats
log ===POST_ABC_STAT_BEGIN===
stat -liberty {lib_path}
log ===POST_ABC_STAT_END===
"""
    script_path = os.path.join(PROJECT_ROOT, "build", "synth.ys")
    with open(script_path, "w") as f:
        f.write(yosys_script)

    result = subprocess.run(
        ["yosys", "-Q", "-s", script_path],
        capture_output=True, text=True, timeout=300
    )

    if result.returncode != 0:
        return {"error": f"yosys failed: {result.stderr[:500]}"}

    return parse_yosys_output(result.stdout)


def parse_yosys_output(output):
    """Extract PPA metrics from Yosys stdout."""
    # Power weights per cell type (leakage_uW, dynamic_uW_per_toggle)
    POWER_MODEL = {
        "NOT":  (0.015, 0.016),
        "BUF":  (0.020, 0.020),
        "NAND": (0.020, 0.024),
        "NOR":  (0.025, 0.026),
        "AND":  (0.030, 0.030),
        "OR":   (0.030, 0.030),
        "XOR":  (0.040, 0.040),
        "DFF":  (0.060, 0.055),   # includes clock switching
        "DFFR": (0.080, 0.060),
    }

    metrics = {
        "cells": 0,
        "levels": 0,
        "mults": 0,
        "dffs": 0,
        "adds": 0,
        "area_um2": 0.0,
        "power_uw": 0.0,
    }

    # --- Pre-techmap stats (high-level cell types) ---
    pre_match = re.search(r'===PRE_TECHMAP_STAT_BEGIN===(.*?)===PRE_TECHMAP_STAT_END===',
                          output, re.DOTALL)
    if pre_match:
        pre = pre_match.group(1)
        m = re.search(r'\$mul\s+(\d+)', pre)
        if m: metrics["mults"] = int(m.group(1))
        for ff_type in [r'\$dff', r'\$adff', r'\$sdff', r'\$dffe', r'\$adffe', r'\$sdffe']:
            m = re.search(ff_type + r'\s+(\d+)', pre)
            if m: metrics["dffs"] += int(m.group(1))
        m = re.search(r'\$add\s+(\d+)', pre)
        if m: metrics["adds"] = int(m.group(1))

    # --- Post-ABC stats (Liberty-mapped) ---
    post_match = re.search(r'===POST_ABC_STAT_BEGIN===(.*?)===POST_ABC_STAT_END===',
                           output, re.DOTALL)
    if post_match:
        post = post_match.group(1)
        m = re.search(r'Number of cells:\s+(\d+)', post)
        if m: metrics["cells"] = int(m.group(1))
        # Area from Liberty
        m = re.search(r'Chip area.*?:\s+([\d.]+)', post)
        if m: metrics["area_um2"] = float(m.group(1))
        # DFF count from mapped netlist
        for pattern in [r'DFFR?\s+(\d+)']:
            for mm in re.finditer(pattern, post):
                if metrics["dffs"] == 0:
                    metrics["dffs"] = int(mm.group(1))

        # Compute power estimate from cell breakdown
        leakage = 0.0
        dynamic = 0.0
        for cell_type, (lkg, dyn) in POWER_MODEL.items():
            m = re.search(rf'\b{cell_type}\s+(\d+)', post)
            if m:
                count = int(m.group(1))
                leakage += count * lkg
                dynamic += count * dyn * 0.15  # assume 15% avg switching activity
        metrics["power_uw"] = round(leakage + dynamic, 1)

    # --- ABC logic levels (delay proxy) ---
    abc_lev = re.findall(r'levels\s*=\s*(\d+)', output)
    if abc_lev:
        metrics["levels"] = int(abc_lev[-1])
    if metrics["levels"] == 0:
        abc_lev2 = re.findall(r'lev\s*=\s*(\d+)', output)
        if abc_lev2:
            metrics["levels"] = int(abc_lev2[-1])

    # Fallback cells
    if metrics["cells"] == 0:
        all_cells = re.findall(r'Number of cells:\s+(\d+)', output)
        if all_cells:
            metrics["cells"] = int(all_cells[-1])

    return metrics


def main():
    parser = argparse.ArgumentParser(description="IC DSE Experiment Evaluator")
    parser.add_argument("-c", "--config", default=os.path.join(PROJECT_ROOT, "config.json"))
    args = parser.parse_args()

    cfg = load_config(args.config)

    # Validate
    ok, reason = validate_config(cfg)
    if not ok:
        print(json.dumps({"pass": False, "reason": f"invalid config: {reason}", "config": cfg}))
        sys.exit(1)

    # Simulation
    sim_pass, sim_output = run_simulation(cfg)
    if not sim_pass:
        print(json.dumps({"pass": False, "reason": f"sim failed: {sim_output[:200]}", "config": cfg}))
        sys.exit(1)

    # Synthesis
    synth_metrics = run_synthesis(cfg)
    if "error" in synth_metrics:
        print(json.dumps({"pass": False, "reason": synth_metrics["error"][:200], "config": cfg}))
        sys.exit(1)

    # Output
    result = {
        "pass": True,
        "cells": synth_metrics["cells"],
        "levels": synth_metrics["levels"],
        "mults": synth_metrics["mults"],
        "dffs": synth_metrics["dffs"],
        "area_um2": synth_metrics.get("area_um2", 0),
        "power_uw": synth_metrics.get("power_uw", 0),
        "config": cfg,
    }
    print(json.dumps(result))


if __name__ == "__main__":
    main()

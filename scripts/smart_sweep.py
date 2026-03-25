#!/usr/bin/env python3
"""
smart_sweep.py — Targeted sweep covering the interesting regions of DSE space.
~100 configurations, ~15 minutes runtime.
"""
import json, subprocess, os, sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Curated parameter combinations: cover the axes that matter
CONFIGS = []

# Axis 1: Architecture × Taps × Width (core tradeoff space)
for arch in [0, 1]:
    for taps in [4, 8, 12, 16]:
        for dw, cw in [(8,8), (8,12), (12,12), (12,16), (16,16), (16,24), (24,16), (24,24)]:
            for symm in [0, 1]:
                CONFIGS.append({"arch":arch, "taps":taps, "dw":dw, "cw":cw,
                                "ow":dw+cw+4, "symm":symm, "reg_in":0, "reg_out":0})

# Axis 2: Pipeline impact (pick representative configs)
for arch in [0, 1]:
    for taps in [8, 16]:
        for dw, cw in [(8,8), (16,16)]:
            for ri, ro in [(1,0), (0,1), (1,1)]:
                CONFIGS.append({"arch":arch, "taps":taps, "dw":dw, "cw":cw,
                                "ow":dw+cw+4, "symm":0, "reg_in":ri, "reg_out":ro})

# Deduplicate
seen = set()
unique = []
for c in CONFIGS:
    key = tuple(sorted(c.items()))
    if key not in seen:
        seen.add(key)
        unique.append(c)
CONFIGS = unique

print(f"Sweep: {len(CONFIGS)} unique configurations")

outpath = os.path.join(PROJECT_ROOT, "results_sweep.tsv")
with open(outpath, "w") as f:
    f.write("exp_id\tarch\ttaps\tdw\tcw\tow\tsymm\treg_in\treg_out\tcells\tlevels\tmults\tdffs\tstatus\n")

done = 0
for i, cfg in enumerate(CONFIGS, 1):
    cfg_path = os.path.join(PROJECT_ROOT, "config.json")
    with open(cfg_path, "w") as f:
        json.dump(cfg, f)

    try:
        result = subprocess.run(
            ["python3", os.path.join(PROJECT_ROOT, "scripts", "evaluate.py")],
            capture_output=True, text=True, timeout=120, cwd=PROJECT_ROOT
        )
        data = json.loads(result.stdout.strip())
        if data.get("pass"):
            with open(outpath, "a") as f:
                f.write(f"{i}\t{cfg['arch']}\t{cfg['taps']}\t{cfg['dw']}\t{cfg['cw']}\t{cfg['ow']}\t{cfg['symm']}\t{cfg['reg_in']}\t{cfg['reg_out']}\t{data['cells']}\t{data['levels']}\t{data['mults']}\t{data['dffs']}\tpass\n")
            done += 1
    except:
        pass

    if i % 20 == 0:
        print(f"  [{i}/{len(CONFIGS)}] done={done}")

print(f"\nComplete: {done}/{len(CONFIGS)} → {outpath}")

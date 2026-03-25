#!/usr/bin/env python3
"""
full_sweep.py — Exhaustive structured sweep of the DSE parameter space.
Generates a comprehensive results_sweep.tsv for high-quality visualization.
"""

import json
import subprocess
import os
import sys
import itertools

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PROJECT_ROOT, "scripts"))

SWEEP = {
    "arch":    [0, 1],
    "taps":    [4, 8, 12, 16],
    "dw":      [8, 12, 16, 24],
    "cw":      [8, 12, 16],
    "symm":    [0, 1],
    "reg_in":  [0, 1],
    "reg_out": [0, 1],
}

def main():
    outpath = os.path.join(PROJECT_ROOT, "results_sweep.tsv")
    header = "exp_id\tarch\ttaps\tdw\tcw\tow\tsymm\treg_in\treg_out\tcells\tlevels\tmults\tdffs\tstatus\n"

    combos = list(itertools.product(
        SWEEP["arch"], SWEEP["taps"], SWEEP["dw"], SWEEP["cw"],
        SWEEP["symm"], SWEEP["reg_in"], SWEEP["reg_out"]
    ))
    print(f"Total combinations: {len(combos)}")

    with open(outpath, "w") as f:
        f.write(header)

    done = 0
    for i, (arch, taps, dw, cw, symm, ri, ro) in enumerate(combos, 1):
        ow = dw + cw + 4
        cfg = {"arch": arch, "taps": taps, "dw": dw, "cw": cw,
               "ow": ow, "symm": symm, "reg_in": ri, "reg_out": ro}

        cfg_path = os.path.join(PROJECT_ROOT, "config.json")
        with open(cfg_path, "w") as f:
            json.dump(cfg, f)

        try:
            result = subprocess.run(
                ["python3", os.path.join(PROJECT_ROOT, "scripts", "evaluate.py")],
                capture_output=True, text=True, timeout=120,
                cwd=PROJECT_ROOT
            )
            data = json.loads(result.stdout.strip())
            if data.get("pass"):
                line = f"{i}\t{arch}\t{taps}\t{dw}\t{cw}\t{ow}\t{symm}\t{ri}\t{ro}\t{data['cells']}\t{data['levels']}\t{data['mults']}\t{data['dffs']}\tpass\n"
                done += 1
            else:
                line = f"{i}\t{arch}\t{taps}\t{dw}\t{cw}\t{ow}\t{symm}\t{ri}\t{ro}\t\t\t\t\tfail\n"
        except Exception as e:
            line = f"{i}\t{arch}\t{taps}\t{dw}\t{cw}\t{ow}\t{symm}\t{ri}\t{ro}\t\t\t\t\terror\n"

        with open(outpath, "a") as f:
            f.write(line)

        if i % 20 == 0:
            print(f"  [{i}/{len(combos)}] done={done}")

    print(f"\nComplete: {done}/{len(combos)} passed → {outpath}")


if __name__ == "__main__":
    main()

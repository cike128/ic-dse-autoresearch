# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

IC Design Space Exploration (DSE) framework using the Karpathy Loop pattern. An AI Agent explores a parameterized FIR filter's architecture space (~7000 valid configurations) to find Pareto-optimal area/delay tradeoffs.

Agent strategy and phase instructions: @program.md

## Key Constraint

**`config.json` is the ONLY file the Agent should modify.** All RTL, testbench, and scripts are read-only during DSE runs.

## Build Commands

```bash
make evaluate   # Full experiment: sim + synth → JSON metrics (primary command)
make sim        # Simulation only (iverilog → vvp, must print "PASS")
make synth      # Synthesis only (yosys, gate-level metrics)
make setup      # Verify tool installation (iverilog, yosys, python3, git)
make clean      # Remove build/ and reports/
```

## Required Tools

- `iverilog` + `vvp` (Icarus Verilog — simulation)
- `yosys` (synthesis)
- `python3` (>=3.6, evaluation engine and plotting)
- `git` (experiment tracking)

## Config Parameters and Constraints

8 parameters in `config.json`: `arch` (0/1), `taps` (4/8/12/16), `dw` (4-32), `cw` (4-32), `ow` (8-64), `symm` (0/1), `reg_in` (0/1), `reg_out` (0/1).

**Critical constraint**: `ow >= dw + cw` — violating this truncates output and fails simulation.

`symm=1` only affects `arch=0` (Direct Form). It has no effect on `arch=1` (Transposed).

## Verification Rules

- Every experiment MUST pass simulation — check for "PASS" in output
- Never treat empty or missing output as a pass
- Synthesis metrics: `cells` (area proxy, minimize), `levels` (delay proxy, minimize)
- Record successful experiments to `results.tsv`

## Git Workflow for DSE

The expected workflow commits each experiment and reverts non-improving configs:
```bash
git commit -m "exp-N: arch=X taps=Y ..."   # after successful experiment
git reset --hard HEAD~1                      # revert if not Pareto-improving
```

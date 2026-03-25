# IC Architecture DSE — AutoResearch Program

## Goal

Find the Pareto-optimal architecture configurations for a parameterized FIR filter,
minimizing **gate-level cell count** (area proxy) and **logic levels** (delay proxy)
through systematic design space exploration.

This is NOT coding style optimization. You are making **architectural decisions** —
choosing filter structure, data widths, pipeline strategy, and resource sharing —
that fundamentally determine the PPA ceiling of the design. These are decisions
that EDA synthesis tools cannot make for you.

## What You Can Modify

**`config.json`** — the ONLY file you modify. It contains these parameters:

| Parameter | Type | Valid Values | Effect |
|-----------|------|-------------|--------|
| `arch`    | Architectural | 0 (Direct Form), 1 (Transposed Form) | Fundamentally different datapaths |
| `taps`    | Architectural | 4, 8, 12, 16 | Filter order — area ∝ taps |
| `dw`      | Width | 4–32 | Input data width — area ∝ width² (multiplier area) |
| `cw`      | Width | 4–32 | Coefficient width — same effect as dw |
| `ow`      | Width | 8–64 | Output width — must be ≥ dw + cw |
| `symm`    | Optimization | 0, 1 | Exploit symmetric coefficients (Direct Form only) |
| `reg_in`  | Pipeline | 0, 1 | Input register — helps timing, costs area |
| `reg_out` | Pipeline | 0, 1 | Output register — helps timing, costs area |

## What You Cannot Modify

- `rtl/fir_filter.v` — the RTL source (read-only, architecture is selected by parameters)
- `tb/tb_fir.v` — the testbench (read-only)
- `scripts/evaluate.py` — the evaluation infrastructure (read-only)
- `Makefile` — build system (read-only)

## How to Run an Experiment

```bash
# 1. Edit config.json with your chosen parameters
# 2. Run evaluation:
make evaluate
# This prints a JSON line with: pass/fail, cells, levels, mults, dffs
# 3. If pass=true, commit and record
# 4. If pass=false, revert config.json and try something else
```

## Metrics

| Metric | Source | Optimize |
|--------|--------|----------|
| `cells` | Gate-level cell count after ABC mapping | **minimize** (area proxy) |
| `levels` | Combinational logic levels from ABC | **minimize** (delay proxy) |
| `mults` | Number of `$mul` cells before techmap | informational — multiplier count |
| `dffs` | Number of flip-flops | informational — register usage |

**Primary objective:** Find configurations that are on the Pareto front of (cells, levels).
A configuration is Pareto-optimal if no other configuration is better in BOTH metrics.

## Constraints

- Simulation MUST pass. Any config that fails simulation is immediately discarded.
- `ow` must be ≥ `dw` + `cw` (avoid overflow truncation).
- `symm=1` only has effect when `arch=0` (Direct Form). With `arch=1` it does nothing.

## Strategy Guidance

### Phase 1: Baseline Mapping (first ~10 experiments)
Establish reference points. Run the baseline config, then try each architectural choice:
- Direct Form (arch=0) vs Transposed Form (arch=1) with same widths
- Narrow widths (dw=8, cw=8) vs wide widths (dw=16, cw=16)
- TAPS=4 vs TAPS=8 vs TAPS=16

### Phase 2: Sensitivity Analysis (~10-20 experiments)
For the most promising architecture, vary ONE parameter at a time:
- Sweep dw from 8 to 24 — how does area scale?
- Sweep taps from 4 to 16 — linear or superlinear?
- Toggle symm — how much do we save?
- Toggle reg_in/reg_out — timing vs area tradeoff

### Phase 3: Pareto Hunt (~20-50 experiments)
Combine insights from Phase 1-2 to find Pareto-optimal points:
- "Minimum area" config: smallest taps + narrowest widths + symmetry
- "Minimum delay" config: transposed form + output register
- "Best tradeoff" configs: points along the Pareto front

### Phase 4: Surprising Combinations (~10-20 experiments)
Try non-obvious combinations that your engineering intuition suggests:
- Does transposed form + narrow width beat direct form + wide width at same quality?
- Can you achieve similar delay with fewer cells by using symmetry + register?
- What happens at extreme widths (dw=4, cw=4)? Is the filter still useful?

## Recording Results

After each successful experiment, append to `results.tsv`:
```
exp_id  arch  taps  dw  cw  ow  symm  reg_in  reg_out  cells  levels  mults  dffs  notes
```

Use `git commit` for each experiment so the history is preserved.

## Per-Experiment Budget

Each experiment (simulation + synthesis) should complete in under **60 seconds**.
If an experiment times out, treat it as a failure and try a simpler configuration.

## What Makes This Different from Hyperparameter Tuning

You are not tuning knobs on a fixed architecture. Each parameter combination represents
a **structurally different circuit**:
- `arch=0, symm=0`: N multipliers + adder chain
- `arch=0, symm=1`: N/2 multipliers + N/2 pre-adders + adder chain
- `arch=1`: N multipliers + register chain (inherently pipelined)

A synthesis tool optimizes the gates WITHIN a given architecture.
You are choosing WHICH architecture to synthesize. This is the design space
that matters most, and it cannot be automated by EDA tools.

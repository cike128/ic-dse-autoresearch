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
# 1. From trunk, create experiment branch:
git checkout autoresearch/mar26
git checkout -b ar/exp-N-<short-tag>

# 2. Edit config.json with your chosen parameters

# 3. Run evaluation:
make evaluate
# This prints a JSON line with: pass/fail, cells, levels, mults, dffs

# 4. Commit on the experiment branch (pass or fail)
# 5. If Pareto-improving: merge back to trunk with --no-ff
# 6. Return to trunk for next experiment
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

## Git Workflow — Branching Strategy

Each experiment runs on its **own branch** forked from the trunk. This produces a
multi-branch DAG that visually shows the exploration tree.

### Per-Experiment Flow

```bash
# 1. Start from trunk
git checkout autoresearch/mar26

# 2. Create experiment branch (naming: ar/exp-<N>-<short-description>)
git checkout -b ar/exp-51-tf-t8-dw4

# 3. Edit config.json, run make evaluate

# 4. Commit result (pass or fail — both are kept)
git add config.json results.tsv
git commit -m "exp-51: TF taps=8 dw=4 cw=4 ow=8 | cells=260 levels=15"

# 5. If pass AND Pareto-improving → merge back to trunk
git checkout autoresearch/mar26
git merge --no-ff ar/exp-51-tf-t8-dw4 -m "merge exp-51: Pareto-improving"

# 6. If pass but NOT Pareto-improving → leave branch, do NOT merge
#    (branch is preserved in history for reference)

# 7. If fail → leave branch with fail commit, do NOT merge
#    The branch documents what was tried and why it failed.

# 8. Return to trunk for next experiment
git checkout autoresearch/mar26
```

### Branch Naming Convention

- `ar/exp-<N>-<short-tag>` — e.g. `ar/exp-51-tf-t8-dw4`, `ar/exp-52-df-symm-t16`
- Keep tags short: arch + key params that distinguish this experiment
- Failed experiments: same naming, the commit message records the failure

### Why Branching

- **Every experiment is preserved** — failed experiments remain as unmerged branches,
  showing what was tried. Linear mode with `git reset` erases failed attempts.
- **Merge commits mark Pareto improvements** — the trunk only advances when a
  genuinely better configuration is found. `--no-ff` ensures merge commits are visible.
- **Visual exploration tree** — tools like `git log --graph` or GitHub's network view
  show the full exploration DAG with branches fanning out from the trunk.

### Recording Results

After each experiment (pass or fail), append to `results.tsv` on the experiment branch:
```
exp_id  arch  taps  dw  cw  ow  symm  reg_in  reg_out  cells  levels  mults  dffs  status  notes
```

The `status` column records: `pass` (merged to trunk), `pass-nonpareto` (kept as branch),
or `fail` (kept as branch with failure reason in notes).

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

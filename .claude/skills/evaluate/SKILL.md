---
name: evaluate
description: Run a single DSE experiment — execute make evaluate, parse JSON metrics, and report results. Use when testing a new config.json configuration.
---

Run a single DSE experiment and report the results.

## Steps

1. Read `config.json` to show the current configuration being tested
2. Validate constraints before running:
   - `ow >= dw + cw` (critical — will fail if violated)
   - `symm=1` only meaningful when `arch=0`
   - Parameter ranges: `arch` 0-1, `taps` 4/8/12/16, `dw` 4-32, `cw` 4-32, `ow` 8-64, `symm` 0-1, `reg_in` 0-1, `reg_out` 0-1
3. Run `make evaluate` and capture output
4. Parse the JSON metrics from stdout: `pass`, `cells`, `levels`, `mults`, `dffs`
5. Report results clearly:
   - PASS/FAIL status
   - Key metrics: cells (area), levels (delay), mults, dffs
   - Compare to previous best if results.tsv exists
6. If the experiment passed, suggest whether to append to `results.tsv`

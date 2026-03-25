---
name: plot
description: Generate Pareto front visualization from results.tsv using the project's plotting script. Use after accumulating experiment results.
---

Generate Pareto front and analysis plots from DSE results.

## Steps

1. Verify `results.tsv` (or `results_sweep.tsv`) exists and has data
2. Run `python3 scripts/plot_pareto.py`
3. Report which plots were generated in `reports/` directory
4. Summarize key findings visible in the data:
   - Pareto-optimal configurations
   - Architecture comparison (Direct vs Transposed)
   - Impact of symmetry optimization
   - Width scaling trends

#!/usr/bin/env python3
"""
plot_git_graph.py — Render DSE experiment history as a Fork/Tower-style Git DAG.

Parallel strategy branches run as vertical railroad tracks.
Each dot = one experiment commit.
Green = Pareto-improving, merges back to main.
"""

import csv, os, sys
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from collections import defaultdict

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ─── Color palette (Fork-style) ──────────────────────────────────────
BRANCH_COLORS = [
    '#3B82F6', '#10B981', '#F59E0B', '#EF4444',
    '#8B5CF6', '#EC4899', '#06B6D4', '#F97316',
    '#6366F1', '#14B8A6',
]
C_MAIN = '#1E293B'
C_PARETO = '#22C55E'
C_BG = '#FFFFFF'
C_TEXT = '#334155'
C_MUTED = '#94A3B8'


def load_experiments(path):
    rows = []
    with open(path) as f:
        for r in csv.DictReader(f, delimiter='\t'):
            if r.get('status') != 'pass':
                continue
            try:
                d = {k: int(r[k]) for k in
                     ['exp_id', 'arch', 'taps', 'dw', 'cw', 'ow',
                      'symm', 'reg_in', 'reg_out', 'cells', 'levels', 'dffs']}
                rows.append(d)
            except (ValueError, KeyError):
                pass
    return rows


def assign_branch(e):
    """Assign each experiment to a strategy branch."""
    if e['reg_in'] or e['reg_out']:
        return 'pipeline-regs'
    if e['dw'] >= 20 or e['cw'] >= 20:
        return 'wide-24/32'
    if e['arch'] == 1 and e['dw'] != e['cw']:
        return 'T-asymmetric'
    if e['arch'] == 1:
        return 'transposed'
    if e['arch'] == 0 and e['symm'] == 0 and e['dw'] == e['cw']:
        return 'D-baseline'
    if e['arch'] == 0 and e['symm'] == 1 and e['dw'] == e['cw']:
        return 'D+symm'
    if e['arch'] == 0 and e['symm'] == 0 and e['dw'] != e['cw']:
        return 'D-asym-nosym'
    if e['arch'] == 0 and e['symm'] == 1 and e['dw'] != e['cw']:
        return 'D+symm-asym'
    return 'other'


def compute_pareto_history(experiments):
    pareto_set = []
    improving = set()
    for e in experiments:
        c, l = e['cells'], e['levels']
        dominated = any(pc <= c and pl <= l and (pc < c or pl < l)
                       for pc, pl in pareto_set)
        if not dominated:
            pareto_set = [(pc, pl) for pc, pl in pareto_set
                         if not (c <= pc and l <= pl and (c < pc or l < pl))]
            pareto_set.append((c, l))
            improving.add(e['exp_id'])
    return improving


def plot_dag(experiments, pareto_ids, outdir):
    # Group into branches
    branch_order = [
        'D-baseline', 'D+symm', 'transposed',
        'D-asym-nosym', 'D+symm-asym', 'T-asymmetric',
        'pipeline-regs', 'wide-24/32',
    ]

    branch_exps = defaultdict(list)
    for e in experiments:
        b = assign_branch(e)
        branch_exps[b].append(e)

    # Only keep branches that have experiments
    active_branches = [b for b in branch_order if branch_exps[b]]
    # Add any not in the predefined order
    for b in branch_exps:
        if b not in active_branches:
            active_branches.append(b)

    n_branches = len(active_branches)
    n_exp = len(experiments)

    # Layout
    col_gap = 1.2
    x_main = 1.0
    x_cols = {b: x_main + (i + 1) * col_gap for i, b in enumerate(active_branches)}
    y_spacing = 0.35

    fig_w = 3 + n_branches * col_gap + 12  # space for labels
    fig_h = max(10, n_exp * y_spacing + 4)
    fig, ax = plt.subplots(figsize=(fig_w, fig_h))
    ax.set_facecolor(C_BG)
    fig.set_facecolor(C_BG)

    # ── Assign y position = global experiment order ──
    exp_y = {}
    for i, e in enumerate(experiments):
        exp_y[e['exp_id']] = i * y_spacing

    y_max = (n_exp - 1) * y_spacing

    # ── Draw main trunk ──
    ax.plot([x_main, x_main], [-0.3, y_max + 0.3],
            color=C_MAIN, linewidth=3, alpha=0.5, zorder=1,
            solid_capstyle='round')

    # ── Draw branch lines ──
    for bi, branch in enumerate(active_branches):
        members = branch_exps[branch]
        if not members:
            continue
        x = x_cols[branch]
        color = BRANCH_COLORS[bi % len(BRANCH_COLORS)]

        ys = [exp_y[e['exp_id']] for e in members]
        y_lo, y_hi = min(ys) - 0.08, max(ys) + 0.08

        # Branch vertical line
        ax.plot([x, x], [y_lo, y_hi],
                color=color, linewidth=2.2, alpha=0.6, zorder=2,
                solid_capstyle='round')

        # Fork line from main
        ax.plot([x_main, x], [y_lo, y_lo],
                color=color, linewidth=1, alpha=0.2, zorder=1)

        # Branch label at top
        ax.text(x, y_lo - 0.4, branch,
                fontsize=7, fontweight='bold', color=color,
                ha='center', va='bottom', rotation=45,
                bbox=dict(boxstyle='round,pad=0.15', fc=color,
                          alpha=0.08, ec=color, linewidth=0.6))

        # ── Commit dots ──
        for e in members:
            y = exp_y[e['exp_id']]
            is_p = e['exp_id'] in pareto_ids
            r = 0.12 if is_p else 0.08

            dot_color = C_PARETO if is_p else color
            dot_alpha = 1.0 if is_p else 0.7

            circle = plt.Circle((x, y), r,
                                fc=dot_color, ec='white',
                                linewidth=1.2 if is_p else 0.8,
                                alpha=dot_alpha, zorder=5)
            ax.add_patch(circle)

            if is_p:
                # Glow
                glow = plt.Circle((x, y), r + 0.05,
                                  fc='none', ec=C_PARETO,
                                  linewidth=1.2, alpha=0.3, zorder=4)
                ax.add_patch(glow)
                # Merge line to main
                ax.plot([x_main, x], [y, y],
                        color=C_PARETO, linewidth=1.5, alpha=0.25, zorder=1)
                dot_main = plt.Circle((x_main, y), 0.08,
                                      fc=C_PARETO, ec='white',
                                      linewidth=0.8, alpha=0.8, zorder=5)
                ax.add_patch(dot_main)

    # ── Experiment labels (right side) ──
    x_label = x_main + (n_branches + 1) * col_gap + 0.5
    for e in experiments:
        y = exp_y[e['exp_id']]
        is_p = e['exp_id'] in pareto_ids
        arch_s = 'D' if e['arch'] == 0 else 'T'
        sym_s = '+S' if e['symm'] else ''
        reg_s = ''
        if e['reg_in'] or e['reg_out']:
            reg_s = f" R{'I' if e['reg_in'] else ''}{'O' if e['reg_out'] else ''}"

        label = (f"{e['exp_id']:>3d}  "
                 f"{arch_s}{sym_s} {e['taps']:>2d}T "
                 f"{e['dw']:>2d}\u00D7{e['cw']:<2d}{reg_s}  "
                 f"{e['cells']:>6,}c {e['levels']:>2d}lv")

        fc = C_TEXT if is_p else C_MUTED
        fw = 'bold' if is_p else 'normal'
        fs = 6.5 if n_exp > 80 else 7.5
        ax.text(x_label, y, label,
                fontsize=fs, fontfamily='monospace',
                color=fc, va='center', ha='left', fontweight=fw)

    # ── Title ──
    ax.text(x_main, -2.0,
            'IC DSE AutoResearch \u2014 Experiment DAG',
            fontsize=15, fontweight='bold', color=C_TEXT, ha='left')
    ax.text(x_main, -1.3,
            f'{n_exp} experiments  \u00B7  '
            f'{len(pareto_ids)} Pareto-improving  \u00B7  '
            f'{n_branches} strategy branches',
            fontsize=9, color=C_MUTED, ha='left')

    # ── Legend ──
    leg_y = y_max + 2.0
    items = [
        (C_MAIN, '\u2588\u2588', 'main'),
        (C_PARETO, '\u25CF', 'Pareto-improving'),
        (BRANCH_COLORS[0], '\u25CF', 'branch commit'),
    ]
    lx = x_main
    for color, sym, label in items:
        ax.text(lx, leg_y, sym, fontsize=10, color=color,
                va='center', ha='left', fontweight='bold')
        ax.text(lx + 0.5, leg_y, label, fontsize=8.5,
                color=C_TEXT, va='center', ha='left')
        lx += 4.0

    ax.set_xlim(-0.2, x_label + 14)
    ax.set_ylim(leg_y + 1.0, -3.0)
    ax.axis('off')

    plt.tight_layout()
    out_path = os.path.join(outdir, 'git_graph.png')
    fig.savefig(out_path, dpi=150, bbox_inches='tight',
                facecolor=C_BG, edgecolor='none')
    print(f"  Git DAG saved to {out_path}")
    plt.close()


def main():
    tsv = os.path.join(PROJECT_ROOT, 'results_sweep.tsv')
    if len(sys.argv) > 1:
        tsv = sys.argv[1]

    experiments = load_experiments(tsv)
    if not experiments:
        print("No experiments found.")
        return

    pareto_ids = compute_pareto_history(experiments)

    branches = defaultdict(int)
    for e in experiments:
        branches[assign_branch(e)] += 1
    print(f"  {len(experiments)} experiments, {len(pareto_ids)} Pareto-improving")
    for b, cnt in sorted(branches.items(), key=lambda x: -x[1]):
        print(f"    {b}: {cnt}")

    outdir = os.path.join(PROJECT_ROOT, 'reports')
    os.makedirs(outdir, exist_ok=True)
    plot_dag(experiments, pareto_ids, outdir)


if __name__ == '__main__':
    main()

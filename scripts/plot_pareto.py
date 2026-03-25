#!/usr/bin/env python3
"""
plot_pareto.py — Publication-quality DSE Pareto visualization
Designed for WeChat Official Account technical articles.

Usage:
    python3 scripts/plot_pareto.py                      # default results_sweep.tsv
    python3 scripts/plot_pareto.py results_sweep.tsv    # explicit path
"""

import csv, sys, os
from collections import defaultdict
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import FancyArrowPatch
import numpy as np

# ─── Styling ───────────────────────────────────────────────────────────
plt.rcParams.update({
    'font.family': 'sans-serif',
    'font.size': 10.5,
    'axes.titlesize': 14,
    'axes.titleweight': 'bold',
    'axes.labelsize': 12,
    'figure.facecolor': '#FAFBFC',
    'axes.facecolor': '#FFFFFF',
    'axes.edgecolor': '#D0D0D0',
    'grid.alpha': 0.25,
    'grid.linewidth': 0.5,
    'axes.spines.top': False,
    'axes.spines.right': False,
})

# Palette — consistent across all charts
PAL = {
    'direct':  '#4A90D9',
    'transp':  '#E8813B',
    'symm':    '#2EAA6F',
    'pareto':  '#D94452',
    'bg':      '#E8ECF0',
    'text':    '#333333',
    'muted':   '#9CA3AF',
}
TAP_COLORS = {4: '#2EAA6F', 8: '#4A90D9', 12: '#9B6FD6', 16: '#D94452'}


def load(path):
    rows = []
    seen = set()
    with open(path) as f:
        for r in csv.DictReader(f, delimiter='\t'):
            if r.get('status') == 'pass' and r.get('cells') and r.get('levels'):
                try:
                    d = {k: int(r[k]) for k in
                        ['exp_id','arch','taps','dw','cw','symm','cells','levels','dffs']}
                    d['area_um2'] = float(r.get('area_um2', 0))
                    d['power_uw'] = float(r.get('power_uw', 0))
                    # Dedup: keep first occurrence of each config
                    key = (d['arch'], d['taps'], d['dw'], d['cw'], d['symm'])
                    if key not in seen:
                        seen.add(key)
                        rows.append(d)
                except (ValueError, KeyError):
                    pass
    return rows


def pareto_front(pts):
    front = []
    for p in pts:
        dominated = any(
            o['cells'] <= p['cells'] and o['levels'] <= p['levels']
            and (o['cells'] < p['cells'] or o['levels'] < p['levels'])
            for o in pts)
        if not dominated:
            front.append(p)
    front.sort(key=lambda x: x['cells'])
    return front


def _dedup_labels(labels, min_dist_x=0.08, min_dist_y=3):
    """Greedily remove overlapping labels (in log-x, linear-y space)."""
    kept = []
    for lx, ly, txt, color in labels:
        overlap = False
        for kx, ky, _, _ in kept:
            if abs(lx - kx) < min_dist_x and abs(ly - ky) < min_dist_y:
                overlap = True
                break
        if not overlap:
            kept.append((lx, ly, txt, color))
    return kept


# ═══════════════════════════════════════════════════════════════════════
# Chart 1: Pareto Front — log-x scatter with per-taps fronts
# ═══════════════════════════════════════════════════════════════════════
def plot_main(data, outdir):
    fig, ax = plt.subplots(figsize=(13, 8))

    taps_groups = defaultdict(list)
    for d in data:
        taps_groups[d['taps']].append(d)

    per_taps_front = {}
    for taps, pts in taps_groups.items():
        per_taps_front[taps] = pareto_front(pts)

    all_front_keys = set()
    for front in per_taps_front.values():
        for p in front:
            all_front_keys.add((p['cells'], p['levels']))

    # ── Background: all non-Pareto points ──
    for d in data:
        if (d['cells'], d['levels']) in all_front_keys:
            continue
        c = PAL['direct'] if d['arch'] == 0 else PAL['transp']
        ax.scatter(d['cells'], d['levels'], c=c, s=30, alpha=0.15,
                   edgecolors='none', zorder=2)

    # ── Per-taps Pareto fronts ──
    all_labels = []
    for taps in sorted(per_taps_front.keys()):
        front = per_taps_front[taps]
        fc = TAP_COLORS.get(taps, '#6B7280')

        # Smooth front line
        if len(front) > 1:
            fx = [p['cells'] for p in front]
            fy = [p['levels'] for p in front]
            ax.plot(fx, fy, color=fc, linewidth=2.5, alpha=0.4,
                    linestyle='-', zorder=3)

        # Pareto points
        for d in front:
            marker = 'o' if d['arch'] == 0 else 'D'
            size = 70 if d['arch'] == 0 else 55
            ax.scatter(d['cells'], d['levels'], c=fc, s=size,
                       alpha=0.85, edgecolors='white', linewidths=1.5,
                       marker=marker, zorder=5)
            if d['symm'] == 1:
                ax.scatter(d['cells'], d['levels'], facecolors='none',
                           edgecolors=PAL['symm'], s=size + 60,
                           linewidths=2, alpha=0.7, zorder=5)

        # Label only endpoints + midpoint of each front (less clutter)
        label_indices = set()
        if len(front) >= 1:
            label_indices.add(0)               # min area
            label_indices.add(len(front) - 1)  # min delay
        if len(front) >= 4:
            label_indices.add(len(front) // 2) # midpoint

        for i in label_indices:
            d = front[i]
            arch_s = "D" if d['arch'] == 0 else "T"
            if d['cw'] != d['dw']:
                lbl = f"{arch_s} {d['dw']}\u00D7{d['cw']}"
            else:
                lbl = f"{arch_s} {d['dw']}b"
            if d['symm']:
                lbl += "/S"
            # Alternate label position: left-end labels go left, right go right
            if i == len(front) - 1 and len(front) > 1:
                xyoff = (-14, -14)
                ha = 'right'
            else:
                xyoff = (14, 6)
                ha = 'left'
            all_labels.append(
                (np.log10(d['cells']), d['levels'], lbl, fc, xyoff, ha))

    # Smart label placement — skip overlaps
    kept = []
    for entry in all_labels:
        lx, ly = entry[0], entry[1]
        overlap = False
        for kx, ky, *_ in kept:
            if abs(lx - kx) < 0.12 and abs(ly - ky) < 5:
                overlap = True
                break
        if not overlap:
            kept.append(entry)

    for lx, ly, txt, color, xyoff, ha in kept:
        ax.annotate(txt, xy=(10**lx, ly),
                    xytext=xyoff, textcoords='offset points',
                    fontsize=7.5, fontweight='bold', color=color, ha=ha,
                    bbox=dict(boxstyle='round,pad=0.15', fc='white',
                              ec=color, alpha=0.85, linewidth=0.7),
                    arrowprops=dict(arrowstyle='-', color=color,
                                   alpha=0.3, linewidth=0.8),
                    zorder=6)

    # ── Region annotations for larger configs ──
    # Find a few representative large-config points to annotate
    region_annots = []
    for d in data:
        if d['cells'] > 20000:
            arch_s = "D" if d['arch'] == 0 else "T"
            sym_s = "+S" if d['symm'] else ""
            lbl = f"{d['taps']}T {arch_s}{sym_s}\n{d['dw']}\u00D7{d['cw']}b"
            region_annots.append((d['cells'], d['levels'], lbl, d))

    # Only label a few extremes in the high range
    if region_annots:
        # Largest area, largest delay, middle
        region_annots.sort(key=lambda x: x[0])
        to_label = []
        to_label.append(region_annots[-1])   # biggest
        to_label.append(region_annots[0])    # smallest of the "big" ones
        if len(region_annots) > 4:
            to_label.append(region_annots[len(region_annots)//2])  # middle

        for cx, cy, lbl, _ in to_label:
            ax.annotate(lbl, xy=(cx, cy),
                        xytext=(-40, 12), textcoords='offset points',
                        fontsize=7, color=PAL['muted'], ha='right',
                        fontstyle='italic',
                        arrowprops=dict(arrowstyle='-', color=PAL['muted'],
                                       alpha=0.3, linewidth=0.6),
                        zorder=6)

    ax.set_xscale('log')
    ax.set_xlabel('Gate-level Cell Count (log scale)', fontsize=12, labelpad=8)
    ax.set_ylabel('Logic Levels (Delay)', fontsize=12, labelpad=8)
    ax.set_title('FIR Filter DSE — Pareto Fronts by Filter Order',
                 fontsize=14, fontweight='bold', pad=10)

    # Custom tick labels
    ax.set_xticks([200, 500, 1000, 2000, 5000, 10000, 20000, 50000, 100000])
    ax.set_xticklabels(['200', '500', '1K', '2K', '5K', '10K', '20K', '50K', '100K'],
                       fontsize=9)
    ax.grid(True, which='major', alpha=0.2)

    # Legend
    elems = [
        Line2D([0],[0], marker='o', color='w', markerfacecolor=PAL['muted'],
               markersize=8, label='Direct Form'),
        Line2D([0],[0], marker='D', color='w', markerfacecolor=PAL['muted'],
               markersize=7, label='Transposed Form'),
        Line2D([0],[0], marker='o', color='w', markerfacecolor='#D1D5DB',
               markeredgecolor=PAL['symm'], markeredgewidth=2,
               markersize=8, label='+ Symmetric Opt.'),
        Line2D([0],[0], color='w', label=''),  # spacer
    ]
    for taps in sorted(TAP_COLORS.keys()):
        elems.append(Line2D([0],[0], marker='s', color='w',
                     markerfacecolor=TAP_COLORS[taps],
                     markersize=8, label=f'{taps}-tap'))
    ax.legend(handles=elems, loc='upper left', fontsize=8.5,
              framealpha=0.92, ncol=2, columnspacing=1.2,
              handletextpad=0.5)

    plt.tight_layout()
    fig.savefig(os.path.join(outdir, 'pareto_front.png'), dpi=180, bbox_inches='tight')
    print(f"  ✓ pareto_front.png")
    plt.close()


# ═══════════════════════════════════════════════════════════════════════
# Chart 2: Symmetry impact — 2x2 facets by taps
# ═══════════════════════════════════════════════════════════════════════
def plot_symm_impact(data, outdir):
    fig, axes = plt.subplots(2, 2, figsize=(12, 9))
    axes = axes.flatten()

    taps_list = [4, 8, 12, 16]
    max_val = 0

    for idx, taps in enumerate(taps_list):
        ax = axes[idx]
        groups = defaultdict(dict)
        for d in data:
            if d['arch'] == 0 and d['taps'] == taps and d['cw'] == d['dw']:
                groups[d['dw']][d['symm']] = d['cells']

        pairs = []
        for dw in sorted(groups.keys()):
            vals = groups[dw]
            if 0 in vals and 1 in vals:
                pct = (vals[0] - vals[1]) / vals[0] * 100
                pairs.append({'dw': dw, 'base': vals[0], 'symm': vals[1], 'saving': pct})

        if not pairs:
            ax.set_visible(False)
            continue

        x = np.arange(len(pairs))
        w = 0.32
        bars_b = ax.bar(x - w/2, [p['base'] for p in pairs], w,
                        label='Standard', color=PAL['direct'], alpha=0.75,
                        edgecolor='white', linewidth=0.5)
        bars_s = ax.bar(x + w/2, [p['symm'] for p in pairs], w,
                        label='Symmetric', color=PAL['symm'], alpha=0.75,
                        edgecolor='white', linewidth=0.5)

        for i, p in enumerate(pairs):
            ax.annotate(f"-{p['saving']:.0f}%",
                        xy=(i + w/2, p['symm']), xytext=(0, 4),
                        textcoords='offset points', fontsize=9,
                        fontweight='bold', color=PAL['pareto'], ha='center')

        ax.set_xticks(x)
        ax.set_xticklabels([f"{p['dw']}b" for p in pairs], fontsize=10)
        ax.set_title(f'{taps}-tap', fontsize=13, fontweight='bold', pad=6)
        ax.grid(axis='y', alpha=0.2)
        ax.spines['left'].set_visible(True)

        local_max = max(p['base'] for p in pairs)
        if local_max > max_val:
            max_val = local_max

        if idx == 0:
            ax.legend(fontsize=9, loc='upper left')
        if idx % 2 == 0:
            ax.set_ylabel('Cell Count', fontsize=11)

    # Uniform y-scale per row for fair comparison
    for row in range(2):
        row_max = max(axes[row*2 + c].get_ylim()[1] for c in range(2)
                      if axes[row*2 + c].get_visible())
        for c in range(2):
            if axes[row*2 + c].get_visible():
                axes[row*2 + c].set_ylim(0, row_max * 1.12)

    fig.suptitle('Symmetric Optimization Savings — Direct Form',
                 fontsize=15, fontweight='bold', y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(os.path.join(outdir, 'symm_impact.png'), dpi=180, bbox_inches='tight')
    print(f"  ✓ symm_impact.png")
    plt.close()


# ═══════════════════════════════════════════════════════════════════════
# Chart 3: Architecture comparison — scatter + connecting lines
# ═══════════════════════════════════════════════════════════════════════
def plot_arch_comparison(data, outdir):
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6.5))

    groups = defaultdict(dict)
    for d in data:
        if d['symm'] == 0 and d['cw'] == d['dw']:
            key = (d['taps'], d['dw'])
            if d['arch'] not in groups[key] or d['cells'] < groups[key][d['arch']]['cells']:
                groups[key][d['arch']] = d

    matched = [(k, groups[k]) for k in sorted(groups.keys())
               if 0 in groups[k] and 1 in groups[k]]
    if not matched:
        return

    # ── Left: Area comparison (log scale) ──
    for i, ((taps, dw), v) in enumerate(matched):
        dc, tc = v[0]['cells'], v[1]['cells']
        color = TAP_COLORS.get(taps, '#6B7280')
        # Horizontal line connecting the pair
        ax1.plot([dc, tc], [i, i], color=color, linewidth=1.5, alpha=0.4, zorder=2)
        ax1.scatter(dc, i, c=PAL['direct'], s=60, marker='o',
                    edgecolors='white', linewidths=1, zorder=4)
        ax1.scatter(tc, i, c=PAL['transp'], s=50, marker='D',
                    edgecolors='white', linewidths=1, zorder=4)
        # Mark winner
        winner = min(dc, tc)
        ax1.scatter(winner, i, facecolors='none', edgecolors=PAL['pareto'],
                    s=85, linewidths=1.5, zorder=5)

    ax1.set_xscale('log')
    ax1.set_yticks(range(len(matched)))
    ax1.set_yticklabels([f"{t}T {w}b" for (t, w), _ in matched], fontsize=9)
    ax1.set_xlabel('Cell Count (log scale)', fontsize=11)
    ax1.set_title('Area: Direct Form smaller\n(all configs)', fontsize=13, fontweight='bold')
    ax1.grid(axis='x', alpha=0.2)
    ax1.invert_yaxis()
    ax1.legend([
        Line2D([0],[0], marker='o', color='w', markerfacecolor=PAL['direct'], markersize=8),
        Line2D([0],[0], marker='D', color='w', markerfacecolor=PAL['transp'], markersize=7),
    ], ['Direct', 'Transposed'], loc='lower right', fontsize=9)

    # ── Right: Delay comparison (linear) ──
    for i, ((taps, dw), v) in enumerate(matched):
        dl, tl = v[0]['levels'], v[1]['levels']
        color = TAP_COLORS.get(taps, '#6B7280')
        ax2.plot([dl, tl], [i, i], color=color, linewidth=1.5, alpha=0.4, zorder=2)
        ax2.scatter(dl, i, c=PAL['direct'], s=60, marker='o',
                    edgecolors='white', linewidths=1, zorder=4)
        ax2.scatter(tl, i, c=PAL['transp'], s=50, marker='D',
                    edgecolors='white', linewidths=1, zorder=4)
        winner = min(dl, tl)
        ax2.scatter(winner, i, facecolors='none', edgecolors=PAL['pareto'],
                    s=85, linewidths=1.5, zorder=5)

    ax2.set_yticks(range(len(matched)))
    ax2.set_yticklabels([f"{t}T {w}b" for (t, w), _ in matched], fontsize=9)
    ax2.set_xlabel('Logic Levels', fontsize=11)
    ax2.set_title('Delay: Transposed always wins\n(constant across taps)',
                  fontsize=13, fontweight='bold')
    ax2.grid(axis='x', alpha=0.2)
    ax2.invert_yaxis()

    fig.suptitle('Direct Form vs Transposed Form — Head-to-Head',
                 fontsize=15, fontweight='bold', y=1.01)
    plt.tight_layout(rect=[0, 0, 1, 0.96])
    fig.savefig(os.path.join(outdir, 'arch_comparison.png'), dpi=180, bbox_inches='tight')
    print(f"  ✓ arch_comparison.png")
    plt.close()


# ═══════════════════════════════════════════════════════════════════════
# Chart 4: Width scaling — log-log with quadratic reference
# ═══════════════════════════════════════════════════════════════════════
def plot_width_scaling(data, outdir):
    fig, ax = plt.subplots(figsize=(10, 6.5))

    markers = {4: 'o', 8: 's', 16: '^'}

    for arch, color, alabel, ls in [
        (0, PAL['direct'], 'Direct', '-'),
        (1, PAL['transp'], 'Transposed', '--'),
    ]:
        for taps in [4, 8, 16]:
            pts = [(d['dw'], d['cells']) for d in data
                   if d['arch'] == arch and d['taps'] == taps
                   and d['symm'] == 0 and d['cw'] == d['dw']]
            if len(pts) < 2:
                continue
            pts.sort()
            xs, ys = zip(*pts)
            ax.plot(xs, ys, color=color, linestyle=ls,
                    linewidth=2, marker=markers.get(taps, 'o'),
                    markersize=6, alpha=0.8,
                    label=f'{alabel} {taps}T')

    # Quadratic reference
    ref_pts = [d for d in data if d['taps']==8 and d['dw']==8
               and d['arch']==0 and d['symm']==0 and d['cw']==d['dw']]
    if ref_pts:
        ref_base = min(d['cells'] for d in ref_pts)
        xr = np.linspace(4, 32, 50)
        yr = ref_base * (xr / 8) ** 2
        ax.plot(xr, yr, 'k:', alpha=0.2, linewidth=2, label='O(width\u00B2) reference')

    ax.set_xscale('log', base=2)
    ax.set_yscale('log')
    ax.set_xticks([4, 6, 8, 10, 12, 16, 24, 32])
    ax.set_xticklabels(['4', '6', '8', '10', '12', '16', '24', '32'])
    ax.set_xlabel('Data Width (bits)', fontsize=12)
    ax.set_ylabel('Cell Count (log scale)', fontsize=12)
    ax.set_title('Area Scaling with Bit Width',
                 fontsize=14, fontweight='bold', pad=10)
    ax.legend(fontsize=8.5, ncol=2, loc='upper left', framealpha=0.9)
    ax.grid(True, which='major', alpha=0.2)
    ax.grid(True, which='minor', alpha=0.08)

    plt.tight_layout()
    fig.savefig(os.path.join(outdir, 'width_scaling.png'), dpi=180, bbox_inches='tight')
    print(f"  ✓ width_scaling.png")
    plt.close()


# ═══════════════════════════════════════════════════════════════════════
# Chart 5: Asymmetric dw/cw — butterfly chart (mirrored bars)
# ═══════════════════════════════════════════════════════════════════════
def plot_asymmetric(data, outdir):
    fig, axes = plt.subplots(1, 2, figsize=(13, 6))

    # Pair exact dw↔cw swaps (compare dw=A,cw=B vs dw=B,cw=A)
    def _find_swap_pairs(data_list, symm_val, taps_val=8):
        by_key = {}
        for d in data_list:
            if d['arch'] == 0 and d['taps'] == taps_val and d['symm'] == symm_val \
               and d['dw'] != d['cw']:
                by_key[(d['dw'], d['cw'])] = d['cells']
        pairs = []
        seen = set()
        for (dw, cw), cells in sorted(by_key.items()):
            pair_key = tuple(sorted((dw, cw)))
            if pair_key in seen:
                continue
            if (cw, dw) in by_key:
                seen.add(pair_key)
                narrow_dw = min(dw, cw)  # the one where dw is narrower
                wide_dw = max(dw, cw)
                cells_narrow = by_key[(narrow_dw, wide_dw)]  # dw small, cw big
                cells_wide = by_key[(wide_dw, narrow_dw)]    # dw big, cw small
                pairs.append({
                    'narrow_dw': narrow_dw, 'wide_cw': wide_dw,
                    'cells_narrow': cells_narrow,
                    'cells_wide': cells_wide,
                    'product': dw * cw,
                })
        pairs.sort(key=lambda x: x['product'])
        return pairs

    pairs_nosymm = _find_swap_pairs(data, 0)
    pairs_symm = _find_swap_pairs(data, 1)

    def _draw_butterfly(ax, pairs, title):
        if not pairs:
            ax.set_visible(False)
            return

        y_pos = 0
        yticks, ylabels = [], []
        max_cells = max(max(p['cells_narrow'], p['cells_wide']) for p in pairs)

        for p in pairs:
            # Blue bar: narrow dw, wide cw
            ax.barh(y_pos + 0.17, p['cells_narrow'], height=0.30,
                    color=PAL['direct'], alpha=0.8, edgecolor='white', linewidth=0.5)
            ax.text(p['cells_narrow'] + max_cells * 0.01, y_pos + 0.17,
                    f"{p['cells_narrow']}", va='center', fontsize=9, fontweight='bold',
                    color=PAL['direct'])
            # Orange bar: wide dw, narrow cw
            ax.barh(y_pos - 0.17, p['cells_wide'], height=0.30,
                    color=PAL['transp'], alpha=0.8, edgecolor='white', linewidth=0.5)
            ax.text(p['cells_wide'] + max_cells * 0.01, y_pos - 0.17,
                    f"{p['cells_wide']}", va='center', fontsize=9, fontweight='bold',
                    color=PAL['transp'])

            # Diff annotation
            diff_pct = (p['cells_wide'] - p['cells_narrow']) / p['cells_narrow'] * 100
            ax.text(max(p['cells_narrow'], p['cells_wide']) + max_cells * 0.06, y_pos,
                    f"{diff_pct:+.0f}%", va='center', fontsize=9,
                    color=PAL['pareto'] if abs(diff_pct) > 5 else PAL['muted'],
                    fontweight='bold')

            yticks.append(y_pos)
            ylabels.append(
                f"{p['narrow_dw']}\u00D7{p['wide_cw']}\nvs "
                f"{p['wide_cw']}\u00D7{p['narrow_dw']}")
            y_pos += 1

        ax.set_yticks(yticks)
        ax.set_yticklabels(ylabels, fontsize=9)
        ax.set_xlabel('Cell Count', fontsize=11)
        ax.set_title(title, fontsize=12, fontweight='bold', pad=8)
        ax.set_xlim(0, max_cells * 1.22)
        ax.grid(axis='x', alpha=0.15)
        ax.legend([
            Line2D([0],[0], color=PAL['transp'], linewidth=8, alpha=0.8),
            Line2D([0],[0], color=PAL['direct'], linewidth=8, alpha=0.8),
        ], ['wide dw, narrow cw', 'narrow dw, wide cw'],
            loc='lower right', fontsize=8.5, framealpha=0.9)

    _draw_butterfly(axes[0], pairs_nosymm,
                    'Without Symmetry\n(dw\u00D7cw \u2248 commutative)')
    _draw_butterfly(axes[1], pairs_symm,
                    'With Symmetry\n(wide dw = smaller multiplier)')

    fig.suptitle('DW vs CW: Does It Matter Which Is Wider?',
                 fontsize=14, fontweight='bold', y=1.01)
    plt.tight_layout(rect=[0, 0, 1, 0.96])
    fig.savefig(os.path.join(outdir, 'asymmetric_discovery.png'), dpi=180, bbox_inches='tight')
    print(f"  ✓ asymmetric_discovery.png")
    plt.close()


# ═══════════════════════════════════════════════════════════════════════
# Chart 6: Transposed levels — clean with shaded band
# ═══════════════════════════════════════════════════════════════════════
def plot_transposed_levels(data, outdir):
    fig, ax = plt.subplots(figsize=(10, 6))

    width_styles = [
        (4, '#2EAA6F', 'o', '4-bit'),
        (6, '#4A90D9', 's', '6-bit'),
        (8, '#9B6FD6', '^', '8-bit'),
        (10, '#D94452', 'D', '10-bit'),
    ]

    for dw, color, marker, wlabel in width_styles:
        # Transposed (solid, thick)
        pts_t = [(d['taps'], d['levels']) for d in data
                 if d['arch'] == 1 and d['dw'] == dw and d['cw'] == dw
                 and d['symm'] == 0]
        if len(pts_t) >= 2:
            pts_t.sort()
            xs, ys = zip(*pts_t)
            ax.plot(xs, ys, color=color, marker=marker, markersize=8,
                    linewidth=2.5, label=f'Transposed {wlabel}', zorder=4)
            # Shade band showing the near-constant behavior
            y_mean = np.mean(ys)
            ax.fill_between(xs, [y_mean - 0.5]*len(xs), [y_mean + 0.5]*len(xs),
                           color=color, alpha=0.06, zorder=1)

        # Direct+Symm (dashed, thinner)
        pts_d = [(d['taps'], d['levels']) for d in data
                 if d['arch'] == 0 and d['dw'] == dw and d['cw'] == dw
                 and d['symm'] == 1]
        if len(pts_d) >= 2:
            pts_d.sort()
            xs, ys = zip(*pts_d)
            ax.plot(xs, ys, color=color, marker=marker, markersize=7,
                    linewidth=1.5, linestyle='--', alpha=0.5,
                    label=f'Direct+Symm {wlabel}', zorder=3)

    ax.set_xlabel('Number of Taps', fontsize=12)
    ax.set_ylabel('Logic Levels (Delay)', fontsize=12)
    ax.set_title('Transposed Form: Delay Independent of Filter Order',
                 fontsize=14, fontweight='bold', pad=10)
    ax.set_xticks([4, 8, 12, 16])
    ax.legend(fontsize=8, ncol=2, loc='upper left', framealpha=0.9)
    ax.grid(True, alpha=0.2)

    # Add annotation
    ax.annotate('Transposed: flat\n(delay \u2260 f(taps))',
                xy=(14, 10), fontsize=10, fontstyle='italic',
                color=PAL['muted'],
                bbox=dict(boxstyle='round,pad=0.4', fc='#F0F4F8', ec='#D0D0D0',
                          linewidth=0.5))

    plt.tight_layout()
    fig.savefig(os.path.join(outdir, 'transposed_levels.png'), dpi=180, bbox_inches='tight')
    print(f"  ✓ transposed_levels.png")
    plt.close()


# ═══════════════════════════════════════════════════════════════════════
# Chart 7: Full PPA — area vs power vs delay bubble chart
# ═══════════════════════════════════════════════════════════════════════
def plot_ppa(data, outdir):
    fig, ax = plt.subplots(figsize=(12, 7.5))

    # Filter configs with area/power data
    ppa = [d for d in data if d['area_um2'] > 0 and d['power_uw'] > 0]
    if not ppa:
        return

    # Bubble size = delay (levels), inverted — fewer levels = bigger bubble = better
    max_lev = max(d['levels'] for d in ppa)
    min_lev = min(d['levels'] for d in ppa)

    for d in ppa:
        # Color by architecture/symm
        if d['arch'] == 0 and d['symm'] == 1:
            c = PAL['symm']
        elif d['arch'] == 0:
            c = PAL['direct']
        else:
            c = PAL['transp']

        # Size inversely proportional to delay (better = bigger)
        norm_lev = (d['levels'] - min_lev) / (max_lev - min_lev + 1)
        size = 20 + 120 * (1 - norm_lev)

        ax.scatter(d['area_um2'] / 1000, d['power_uw'],
                   c=c, s=size, alpha=0.5, edgecolors='white',
                   linewidths=0.5, zorder=3)

    ax.set_xscale('log')
    ax.set_yscale('log')
    ax.set_xlabel('Area (\u00D710\u00B3 \u03BCm\u00B2)', fontsize=12)
    ax.set_ylabel('Power (\u03BCW)', fontsize=12)
    ax.set_title('Full PPA Space — Area vs Power\n'
                 'Bubble size \u221D 1/delay (bigger = faster)',
                 fontsize=14, fontweight='bold', pad=10)
    ax.grid(True, which='major', alpha=0.2)
    ax.grid(True, which='minor', alpha=0.06)

    ax.legend([
        Line2D([0],[0], marker='o', color='w', markerfacecolor=PAL['direct'],
               markersize=9, label='Direct'),
        Line2D([0],[0], marker='o', color='w', markerfacecolor=PAL['symm'],
               markersize=9, label='Direct+Symm'),
        Line2D([0],[0], marker='o', color='w', markerfacecolor=PAL['transp'],
               markersize=9, label='Transposed'),
    ], ['Direct', 'Direct+Symm', 'Transposed'],
        loc='upper left', fontsize=9, framealpha=0.9)

    plt.tight_layout()
    fig.savefig(os.path.join(outdir, 'ppa_bubble.png'), dpi=180, bbox_inches='tight')
    print(f"  ✓ ppa_bubble.png")
    plt.close()


# ═══════════════════════════════════════════════════════════════════════
# Chart 8: ADP comparison — cleaner version
# ═══════════════════════════════════════════════════════════════════════
def plot_adp(data, outdir):
    fig, axes = plt.subplots(1, 3, figsize=(15, 5.5))

    specs = [
        (4, 4, '4-tap 4-bit'),
        (8, 8, '8-tap 8-bit'),
        (16, 8, '16-tap 8-bit'),
    ]

    colors_map = {
        'Direct': PAL['direct'],
        'Direct+Symm': PAL['symm'],
        'Transposed': PAL['transp'],
    }

    for ax, (taps, dw, title) in zip(axes, specs):
        groups = {}
        for d in data:
            if d['taps'] == taps and d['dw'] == dw and d['cw'] == dw:
                if d['arch'] == 0 and d['symm'] == 1:
                    key = 'Direct+Symm'
                elif d['arch'] == 0 and d['symm'] == 0:
                    key = 'Direct'
                elif d['arch'] == 1:
                    key = 'Transposed'
                else:
                    continue
                adp = d['cells'] * d['levels']
                if key not in groups or adp < groups[key]['adp']:
                    groups[key] = {'cells': d['cells'], 'levels': d['levels'], 'adp': adp}

        if not groups:
            continue

        arch_order = ['Direct', 'Direct+Symm', 'Transposed']
        present = [a for a in arch_order if a in groups]
        x = np.arange(len(present))

        adps = [groups[a]['adp'] for a in present]
        colors = [colors_map[a] for a in present]

        bars = ax.bar(x, adps, color=colors, alpha=0.8, width=0.55,
                      edgecolor='white', linewidth=0.5)

        for i, (a, bar) in enumerate(zip(present, bars)):
            g = groups[a]
            ax.text(i, g['adp'] + max(adps)*0.03,
                    f"{g['cells']}\u00D7{g['levels']}\n= {g['adp']:,}",
                    ha='center', fontsize=8.5, fontweight='bold',
                    color=PAL['text'])

        best = min(adps)
        for i, adp in enumerate(adps):
            if adp == best:
                ax.scatter(i, 0, marker='^', color=PAL['pareto'], s=80, zorder=5)

        ax.set_xticks(x)
        ax.set_xticklabels(present, fontsize=9.5, rotation=15, ha='right')
        ax.set_title(title, fontsize=13, fontweight='bold')
        ax.set_ylim(0, max(adps) * 1.25)
        ax.grid(axis='y', alpha=0.15)
        if list(axes).index(ax) == 0:
            ax.set_ylabel('Area \u00D7 Delay Product', fontsize=11)

    fig.suptitle('Area-Delay Product: Lower = Better Overall',
                 fontsize=14, fontweight='bold', y=1.01)
    plt.tight_layout(rect=[0, 0, 1, 0.96])
    fig.savefig(os.path.join(outdir, 'adp_comparison.png'), dpi=180, bbox_inches='tight')
    print(f"  ✓ adp_comparison.png")
    plt.close()


# ═══════════════════════════════════════════════════════════════════════
def print_summary(data):
    front = pareto_front(data)
    cells = [d['cells'] for d in data]
    levels = [d['levels'] for d in data]
    print(f"\n{'='*65}")
    print(f"  DSE Summary: {len(data)} unique configs evaluated")
    print(f"  Global Pareto Front: {len(front)} optimal points")
    print(f"{'='*65}")
    print(f"  Area:  {min(cells):,} – {max(cells):,} cells ({max(cells)/min(cells):.0f}x range)")
    print(f"  Delay: {min(levels)} – {max(levels)} levels ({max(levels)/min(levels):.1f}x range)")
    print(f"\n  {'Arch':<12} {'Taps':>4} {'DW':>4} {'CW':>4} {'Symm':>5} {'Cells':>7} {'Levels':>7}")
    print(f"  {'-'*12} {'-'*4} {'-'*4} {'-'*4} {'-'*5} {'-'*7} {'-'*7}")
    for p in front:
        arch = "Direct" if p['arch'] == 0 else "Transposed"
        sym = "Yes" if p['symm'] else "No"
        print(f"  {arch:<12} {p['taps']:>4} {p['dw']:>4} {p['cw']:>4} {sym:>5} {p['cells']:>7,} {p['levels']:>7}")
    print()


def main():
    tsv = sys.argv[1] if len(sys.argv) > 1 else "results_sweep.tsv"
    if not os.path.exists(tsv):
        tsv = "results.tsv"
    if not os.path.exists(tsv):
        print("No results file found.")
        sys.exit(1)

    data = load(tsv)
    if not data:
        print("No valid data.")
        sys.exit(1)

    outdir = "reports"
    os.makedirs(outdir, exist_ok=True)

    print_summary(data)
    print("Generating charts:")
    plot_main(data, outdir)
    plot_symm_impact(data, outdir)
    plot_arch_comparison(data, outdir)
    plot_width_scaling(data, outdir)
    plot_asymmetric(data, outdir)
    plot_transposed_levels(data, outdir)
    plot_ppa(data, outdir)
    plot_adp(data, outdir)
    print(f"\nAll charts saved to {outdir}/")


if __name__ == "__main__":
    main()

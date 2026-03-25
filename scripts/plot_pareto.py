#!/usr/bin/env python3
"""
plot_pareto.py — Publication-quality DSE Pareto visualization
Designed for WeChat Official Account technical articles.
Generates 4 charts: Pareto scatter, symmetry impact, arch comparison, width scaling.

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
import numpy as np

# ─── Styling ───────────────────────────────────────────────────────────
plt.rcParams.update({
    'font.family': 'sans-serif',
    'font.size': 11,
    'axes.titlesize': 15,
    'axes.titleweight': 'bold',
    'axes.labelsize': 12,
    'figure.facecolor': '#FAFBFC',
    'axes.facecolor': '#FFFFFF',
    'axes.edgecolor': '#CCCCCC',
    'grid.alpha': 0.3,
    'grid.linewidth': 0.5,
})

C_DIRECT    = '#3B82F6'
C_TRANSP    = '#F97316'
C_PARETO    = '#EF4444'
C_SYMM_RING = '#10B981'
TAP_SIZE    = {4: 40, 8: 80, 12: 130, 16: 190}


def load(path):
    rows = []
    with open(path) as f:
        for r in csv.DictReader(f, delimiter='\t'):
            if r.get('status') == 'pass' and r.get('cells') and r.get('levels'):
                try:
                    d = {k: int(r[k]) for k in
                        ['exp_id','arch','taps','dw','cw','symm','cells','levels','dffs']}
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


def plot_main(data, outdir):
    """Main scatter: per-taps Pareto fronts — the money chart for the article."""
    fig, ax = plt.subplots(figsize=(13, 8.5))

    # Compute per-taps Pareto fronts
    taps_groups = defaultdict(list)
    for d in data:
        taps_groups[d['taps']].append(d)

    per_taps_front = {}
    for taps, pts in taps_groups.items():
        front = []
        for p in pts:
            dominated = any(
                o['cells'] <= p['cells'] and o['levels'] <= p['levels']
                and (o['cells'] < p['cells'] or o['levels'] < p['levels'])
                for o in pts)
            if not dominated:
                front.append(p)
        front.sort(key=lambda x: x['cells'])
        per_taps_front[taps] = front

    all_front_keys = set()
    for front in per_taps_front.values():
        for p in front:
            all_front_keys.add((p['cells'], p['levels']))

    # ── Background: all non-Pareto points ──
    for d in data:
        if (d['cells'], d['levels']) in all_front_keys:
            continue
        c = C_DIRECT if d['arch'] == 0 else C_TRANSP
        s = TAP_SIZE.get(d['taps'], 80)
        ax.scatter(d['cells'], d['levels'], c=c, s=s, alpha=0.2,
                   edgecolors='white', linewidths=0.3, zorder=2)
        if d['symm'] == 1:
            ax.scatter(d['cells'], d['levels'], facecolors='none',
                       edgecolors=C_SYMM_RING, s=s+40, linewidths=1,
                       alpha=0.3, zorder=2)

    # ── Per-taps Pareto front lines + points ──
    tap_colors = {4: '#22C55E', 8: '#3B82F6', 12: '#A855F7', 16: '#EF4444'}

    for taps in sorted(per_taps_front.keys()):
        front = per_taps_front[taps]
        fc = tap_colors.get(taps, '#6B7280')

        # Staircase line
        if len(front) > 1:
            fx, fy = [], []
            for p in front:
                if fx:
                    fx.append(p['cells']); fy.append(fy[-1])
                fx.append(p['cells']); fy.append(p['levels'])
            ax.plot(fx, fy, color=fc, linewidth=2.5, alpha=0.5,
                    linestyle='--', zorder=4)

        # Pareto points
        for d in front:
            marker = 'o' if d['arch'] == 0 else 'D'  # Diamond for Transposed
            edge = fc
            ax.scatter(d['cells'], d['levels'], c=fc, s=TAP_SIZE.get(taps,80)*1.3,
                       alpha=0.9, edgecolors='white', linewidths=2,
                       marker=marker, zorder=5)
            if d['symm'] == 1:
                ax.scatter(d['cells'], d['levels'], facecolors='none',
                           edgecolors=C_SYMM_RING, s=TAP_SIZE.get(taps,80)+80,
                           linewidths=2.5, alpha=0.8, zorder=5)

        # Label the front
        for d in front:
            arch_s = "D" if d['arch'] == 0 else "T"
            if d.get('cw', d['dw']) != d['dw']:
                lbl = f"{arch_s}/{d['dw']}x{d['cw']}"
            else:
                lbl = f"{arch_s}/{d['dw']}b"
            if d['symm']: lbl += "/S"
            ax.annotate(lbl, xy=(d['cells'], d['levels']),
                        xytext=(12, 8), textcoords='offset points',
                        fontsize=7.5, fontweight='bold', color=fc,
                        bbox=dict(boxstyle='round,pad=0.15', fc='white',
                                  ec=fc, alpha=0.8, linewidth=0.8),
                        zorder=6)

    # ── "Spec zones" — shade regions for each taps level ──
    for taps in sorted(taps_groups.keys()):
        pts = taps_groups[taps]
        min_c = min(p['cells'] for p in pts)
        max_c = max(p['cells'] for p in pts)
        min_l = min(p['levels'] for p in pts)
        max_l = max(p['levels'] for p in pts)
        fc = tap_colors.get(taps, '#6B7280')
        rect = plt.Rectangle((min_c - 20, min_l - 2),
                              max_c - min_c + 40, max_l - min_l + 4,
                              facecolor=fc, alpha=0.04, edgecolor=fc,
                              linewidth=1, linestyle=':', zorder=1)
        ax.add_patch(rect)
        ax.text(max_c + 30, (min_l + max_l) / 2, f'{taps}-tap',
                fontsize=10, fontweight='bold', color=fc, alpha=0.6,
                va='center', zorder=1)

    ax.set_xlabel('Gate-level Cell Count  →  Area', fontsize=13, labelpad=8)
    ax.set_ylabel('Combinational Logic Levels  →  Delay', fontsize=13, labelpad=8)
    ax.set_title('FIR Filter Architecture DSE — Per-Spec Pareto Fronts\n'
                 'Each tap-count band = a different system spec; '
                 'Pareto points show best tradeoffs within each',
                 fontsize=13, fontweight='bold', pad=12)
    ax.grid(True, alpha=0.2)

    # Legend
    elems = [
        Line2D([0],[0], marker='o', color='w', markerfacecolor='#9CA3AF',
               markersize=10, label='Direct Form (circle)'),
        Line2D([0],[0], marker='D', color='w', markerfacecolor='#9CA3AF',
               markersize=9, label='Transposed Form (diamond)'),
        Line2D([0],[0], marker='o', color='w', markerfacecolor='#D1D5DB',
               markeredgecolor=C_SYMM_RING, markeredgewidth=2.5,
               markersize=10, label='Symmetric Optimization (green ring)'),
    ]
    for taps in sorted(tap_colors.keys()):
        elems.append(Line2D([0],[0], marker='s', color='w',
                     markerfacecolor=tap_colors[taps],
                     markersize=9, label=f'{taps}-tap spec'))
    ax.legend(handles=elems, loc='upper left', fontsize=9,
              framealpha=0.92, ncol=2, columnspacing=1)

    plt.tight_layout()
    fig.savefig(os.path.join(outdir, 'pareto_front.png'), dpi=180, bbox_inches='tight')
    print(f"  ✓ pareto_front.png")
    plt.close()


def plot_symm_impact(data, outdir):
    """Symmetry optimization savings — Direct Form only."""
    fig, ax = plt.subplots(figsize=(11, 5.5))

    groups = defaultdict(dict)
    for d in data:
        if d['arch'] == 0:
            groups[(d['taps'], d['dw'])][d['symm']] = d['cells']

    pairs = []
    for (taps, dw), vals in sorted(groups.items()):
        if 0 in vals and 1 in vals:
            pct = (vals[0] - vals[1]) / vals[0] * 100
            pairs.append({'label': f"{taps}T\n{dw}b", 'base': vals[0],
                          'symm': vals[1], 'saving': pct})

    if not pairs:
        return

    x = np.arange(len(pairs))
    w = 0.35
    ax.bar(x - w/2, [p['base'] for p in pairs], w,
           label='Standard', color=C_DIRECT, alpha=0.7)
    ax.bar(x + w/2, [p['symm'] for p in pairs], w,
           label='Symmetric Optimization', color=C_SYMM_RING, alpha=0.7)

    for i, p in enumerate(pairs):
        if abs(p['saving']) > 0.5:
            color = C_PARETO if p['saving'] > 0 else '#6B7280'
            ax.annotate(f"-{p['saving']:.0f}%",
                        xy=(i + w/2, p['symm']), xytext=(0, 5),
                        textcoords='offset points', fontsize=9,
                        fontweight='bold', color=color, ha='center')

    ax.set_xticks(x)
    ax.set_xticklabels([p['label'] for p in pairs])
    ax.set_xlabel('Configuration (Taps / Data Width)', fontsize=12)
    ax.set_ylabel('Gate-level Cell Count', fontsize=12)
    ax.set_title('Symmetric Coefficient Optimization — Direct Form Area Savings',
                 pad=12, fontsize=14, fontweight='bold')
    ax.legend(fontsize=10)
    ax.grid(axis='y', alpha=0.25)

    plt.tight_layout()
    fig.savefig(os.path.join(outdir, 'symm_impact.png'), dpi=180, bbox_inches='tight')
    print(f"  ✓ symm_impact.png")
    plt.close()


def plot_arch_comparison(data, outdir):
    """Side-by-side: Direct vs Transposed — area and delay."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6))

    groups = defaultdict(dict)
    for d in data:
        if d['symm'] == 0:
            groups[(d['taps'], d['dw'])][d['arch']] = d

    matched = [(k, groups[k]) for k in sorted(groups.keys())
               if 0 in groups[k] and 1 in groups[k]]
    if not matched:
        return

    labels = [f"{t}T/{w}b" for (t, w), _ in matched]
    x = np.arange(len(labels))
    w = 0.35

    dc = [v[0]['cells'] for _, v in matched]
    tc = [v[1]['cells'] for _, v in matched]
    ax1.bar(x - w/2, dc, w, label='Direct Form', color=C_DIRECT, alpha=0.75)
    ax1.bar(x + w/2, tc, w, label='Transposed Form', color=C_TRANSP, alpha=0.75)

    # Mark winner
    for i in range(len(matched)):
        winner_x = (x[i] - w/2) if dc[i] < tc[i] else (x[i] + w/2)
        winner_y = min(dc[i], tc[i])
        ax1.scatter(winner_x, winner_y - 30, marker='v', color=C_PARETO, s=40, zorder=5)

    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, rotation=45, ha='right', fontsize=9)
    ax1.set_ylabel('Cell Count (Area)', fontsize=11)
    ax1.set_title('Area: Direct Form Wins', fontsize=13, fontweight='bold')
    ax1.legend(fontsize=9)
    ax1.grid(axis='y', alpha=0.25)

    dl = [v[0]['levels'] for _, v in matched]
    tl = [v[1]['levels'] for _, v in matched]
    ax2.bar(x - w/2, dl, w, label='Direct Form', color=C_DIRECT, alpha=0.75)
    ax2.bar(x + w/2, tl, w, label='Transposed Form', color=C_TRANSP, alpha=0.75)

    for i in range(len(matched)):
        winner_x = (x[i] - w/2) if dl[i] < tl[i] else (x[i] + w/2)
        winner_y = min(dl[i], tl[i])
        ax2.scatter(winner_x, winner_y - 1, marker='v', color=C_PARETO, s=40, zorder=5)

    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, rotation=45, ha='right', fontsize=9)
    ax2.set_ylabel('Logic Levels (Delay)', fontsize=11)
    ax2.set_title('Delay: Architecture Advantage Depends on Config',
                  fontsize=13, fontweight='bold')
    ax2.legend(fontsize=9)
    ax2.grid(axis='y', alpha=0.25)

    fig.suptitle('Direct Form vs Transposed Form — Head-to-Head',
                 fontsize=15, fontweight='bold', y=1.02)
    plt.tight_layout()
    fig.savefig(os.path.join(outdir, 'arch_comparison.png'), dpi=180, bbox_inches='tight')
    print(f"  ✓ arch_comparison.png")
    plt.close()


def plot_width_scaling(data, outdir):
    """Area scaling with bit width — demonstrates quadratic growth."""
    fig, ax = plt.subplots(figsize=(10, 6))

    styles = {4: ':', 8: '--', 12: '-.', 16: '-'}

    for arch, color, alabel in [(0, C_DIRECT, 'Direct'), (1, C_TRANSP, 'Transposed')]:
        for taps in [4, 8, 16]:
            pts = [(d['dw'], d['cells']) for d in data
                   if d['arch'] == arch and d['taps'] == taps and d['symm'] == 0]
            if len(pts) < 2:
                continue
            pts.sort()
            xs, ys = zip(*pts)
            ax.plot(xs, ys, color=color, linestyle=styles.get(taps, '-'),
                    linewidth=2, marker='o', markersize=6, alpha=0.8,
                    label=f'{alabel} {taps}T')

    # Quadratic reference
    ref_pts = [d for d in data if d['taps']==8 and d['dw']==8 and d['arch']==0 and d['symm']==0]
    if ref_pts:
        ref_base = min(d['cells'] for d in ref_pts)
        xr = np.linspace(4, 32, 50)
        yr = ref_base * (xr / 8) ** 2
        ax.plot(xr, yr, 'k:', alpha=0.25, linewidth=2, label='O(width²) reference')

    ax.set_xlabel('Data Width (bits)', fontsize=12)
    ax.set_ylabel('Gate-level Cell Count (Area)', fontsize=12)
    ax.set_title('Area Scaling with Bit Width — "Enough Precision" Matters Most',
                 fontsize=14, fontweight='bold', pad=12)
    ax.legend(fontsize=9, ncol=2, loc='upper left')
    ax.grid(True, alpha=0.25)

    plt.tight_layout()
    fig.savefig(os.path.join(outdir, 'width_scaling.png'), dpi=180, bbox_inches='tight')
    print(f"  ✓ width_scaling.png")
    plt.close()


def plot_asymmetric(data, outdir):
    """Asymmetric dw/cw: the biggest surprise — narrow dw + wide cw costs almost nothing."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6))

    # Left: taps=16 Direct Form, dw=4 with varying cw
    pts_dw4 = [(d['cw'], d['cells'], d['levels']) for d in data
               if d['arch'] == 0 and d['taps'] == 16 and d['dw'] == 4
               and d['symm'] == 1 and d.get('cw', d['dw']) in [4, 8, 12, 16, 32]]
    pts_cw4 = [(d['dw'], d['cells'], d['levels']) for d in data
               if d['arch'] == 0 and d['taps'] == 16 and d.get('cw', d['dw']) == 4
               and d['symm'] == 1 and d['dw'] in [4, 8, 12, 16, 24, 32]]

    if pts_dw4:
        pts_dw4.sort()
        xs, cs, ls = zip(*pts_dw4)
        ax1.bar([str(x) for x in xs], cs, color=C_DIRECT, alpha=0.8)
        for i, (x, c, l) in enumerate(zip(xs, cs, ls)):
            ax1.text(i, c + 20, f'{c}', ha='center', fontsize=9, fontweight='bold')
        ax1.set_xlabel('Coefficient Width (cw)', fontsize=12)
        ax1.set_ylabel('Cell Count', fontsize=12)
        ax1.set_title('Fixed dw=4: Widening cw\n(16-tap Direct+Symm)',
                       fontsize=12, fontweight='bold')

    if pts_cw4:
        pts_cw4.sort()
        xs, cs, ls = zip(*pts_cw4)
        ax2.bar([str(x) for x in xs], cs, color=C_TRANSP, alpha=0.8)
        for i, (x, c, l) in enumerate(zip(xs, cs, ls)):
            ax2.text(i, c + 20, f'{c}', ha='center', fontsize=9, fontweight='bold')
        ax2.set_xlabel('Data Width (dw)', fontsize=12)
        ax2.set_ylabel('Cell Count', fontsize=12)
        ax2.set_title('Fixed cw=4: Widening dw\n(16-tap Direct+Symm)',
                       fontsize=12, fontweight='bold')

    fig.suptitle('DW vs CW Scaling — Same Multiplier Budget, Different Splits',
                 fontsize=14, fontweight='bold', y=1.02)
    plt.tight_layout()
    fig.savefig(os.path.join(outdir, 'asymmetric_discovery.png'), dpi=180, bbox_inches='tight')
    print(f"  ✓ asymmetric_discovery.png")
    plt.close()


def plot_transposed_levels(data, outdir):
    """Transposed Form levels stay constant with taps — the key architectural insight."""
    fig, ax = plt.subplots(figsize=(10, 6))

    for dw, color, marker in [(4, '#22C55E', 'o'), (6, '#3B82F6', 's'),
                                (8, '#A855F7', '^'), (10, '#EF4444', 'D')]:
        # Transposed
        pts_t = [(d['taps'], d['levels']) for d in data
                 if d['arch'] == 1 and d['dw'] == dw and d.get('cw', d['dw']) == dw
                 and d['symm'] == 0]
        if len(pts_t) >= 2:
            pts_t.sort()
            xs, ys = zip(*pts_t)
            ax.plot(xs, ys, color=color, marker=marker, markersize=8,
                    linewidth=2.5, label=f'Transposed dw={dw}')

        # Direct
        pts_d = [(d['taps'], d['levels']) for d in data
                 if d['arch'] == 0 and d['dw'] == dw and d.get('cw', d['dw']) == dw
                 and d['symm'] == 1]
        if len(pts_d) >= 2:
            pts_d.sort()
            xs, ys = zip(*pts_d)
            ax.plot(xs, ys, color=color, marker=marker, markersize=8,
                    linewidth=1.5, linestyle='--', alpha=0.6,
                    label=f'Direct+Symm dw={dw}')

    ax.set_xlabel('Number of Taps', fontsize=12)
    ax.set_ylabel('Logic Levels (Delay Proxy)', fontsize=12)
    ax.set_title('Transposed Form: Delay Independent of Filter Order\n'
                 'Solid = Transposed, Dashed = Direct+Symm (tight ow)',
                 fontsize=13, fontweight='bold', pad=12)
    ax.set_xticks([4, 8, 12, 16])
    ax.legend(fontsize=8.5, ncol=2, loc='upper left')
    ax.grid(True, alpha=0.25)

    plt.tight_layout()
    fig.savefig(os.path.join(outdir, 'transposed_levels.png'), dpi=180, bbox_inches='tight')
    print(f"  ✓ transposed_levels.png")
    plt.close()


def plot_adp(data, outdir):
    """Area-Delay Product comparison: the real PPA metric."""
    fig, axes = plt.subplots(1, 3, figsize=(16, 5.5))

    specs = [
        (4, 4, 4, '4-tap 4bit'),
        (8, 8, 8, '8-tap 8bit'),
        (16, 8, 8, '16-tap 8bit'),
    ]

    for ax, (taps, dw, cw, title) in zip(axes, specs):
        groups = {}
        for d in data:
            if d['taps'] == taps and d['dw'] == dw and d.get('cw', d['dw']) == cw:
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
        colors_map = {'Direct': C_DIRECT, 'Direct+Symm': C_SYMM_RING, 'Transposed': C_TRANSP}
        present = [a for a in arch_order if a in groups]
        x = np.arange(len(present))

        adps = [groups[a]['adp'] for a in present]
        colors = [colors_map[a] for a in present]

        bars = ax.bar(x, adps, color=colors, alpha=0.8, width=0.6)
        for i, (a, bar) in enumerate(zip(present, bars)):
            g = groups[a]
            ax.text(i, g['adp'] + max(adps)*0.02,
                    f"{g['cells']}×{g['levels']}\n={g['adp']:,}",
                    ha='center', fontsize=8, fontweight='bold')

        best = min(adps)
        for i, adp in enumerate(adps):
            if adp == best:
                ax.scatter(i, adp * 0.95, marker='v', color=C_PARETO, s=80, zorder=5)

        ax.set_xticks(x)
        ax.set_xticklabels(present, fontsize=10)
        ax.set_title(title, fontsize=13, fontweight='bold')
        ax.set_ylabel('Area × Delay Product (lower=better)', fontsize=10)
        ax.grid(axis='y', alpha=0.2)

    fig.suptitle('Area-Delay Product (ADP): Who Wins When You Consider Both?',
                 fontsize=14, fontweight='bold', y=1.02)
    plt.tight_layout()
    fig.savefig(os.path.join(outdir, 'adp_comparison.png'), dpi=180, bbox_inches='tight')
    print(f"  ✓ adp_comparison.png")
    plt.close()


def print_summary(data):
    front = pareto_front(data)
    cells = [d['cells'] for d in data]
    levels = [d['levels'] for d in data]
    print(f"\n{'='*65}")
    print(f"  DSE Summary: {len(data)} configurations evaluated")
    print(f"  Pareto Front: {len(front)} optimal points")
    print(f"{'='*65}")
    print(f"  Area:  {min(cells):,} – {max(cells):,} cells ({max(cells)/min(cells):.1f}x)")
    print(f"  Delay: {min(levels)} – {max(levels)} levels ({max(levels)/min(levels):.1f}x)")
    print(f"\n  {'Arch':<12} {'Taps':>4} {'DW':>4} {'CW':>4} {'Symm':>5} {'Cells':>7} {'Levels':>7}")
    print(f"  {'-'*12} {'-'*4} {'-'*4} {'-'*4} {'-'*5} {'-'*7} {'-'*7}")
    for p in front:
        arch = "Direct" if p['arch'] == 0 else "Transposed"
        sym = "Yes" if p['symm'] else "No"
        cw = p.get('cw', p['dw'])
        print(f"  {arch:<12} {p['taps']:>4} {p['dw']:>4} {cw:>4} {sym:>5} {p['cells']:>7,} {p['levels']:>7}")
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
    plot_adp(data, outdir)
    print(f"\nAll charts saved to {outdir}/")


if __name__ == "__main__":
    main()

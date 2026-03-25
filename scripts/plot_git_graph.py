#!/usr/bin/env python3
"""
plot_git_graph.py — Render git history as a publication-quality timeline image.
Shows the DSE exploration journey as a visual commit graph.
"""

import subprocess
import os
import re
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Circle
from matplotlib.lines import Line2D
import numpy as np
from datetime import datetime

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ─── Styling ───
PAL = {
    'bg':       '#F8FAFC',
    'line':     '#94A3B8',
    'node':     '#3B82F6',
    'node_fix': '#EF4444',
    'node_exp': '#10B981',
    'node_art': '#F59E0B',
    'node_cur': '#8B5CF6',
    'text':     '#1E293B',
    'text2':    '#64748B',
    'hash':     '#94A3B8',
    'tag_bg':   '#EFF6FF',
    'tag_border': '#BFDBFE',
}

def get_commits():
    """Get commits from git log."""
    result = subprocess.run(
        ['git', 'log', '--all', '--format=%h|%s|%ai|%an', '--reverse'],
        capture_output=True, text=True, cwd=PROJECT_ROOT
    )
    commits = []
    for line in result.stdout.strip().split('\n'):
        if not line:
            continue
        parts = line.split('|', 3)
        if len(parts) < 4:
            continue
        hash_, msg, date_str, author = parts
        dt = datetime.strptime(date_str[:19], '%Y-%m-%d %H:%M:%S')
        commits.append({
            'hash': hash_,
            'msg': msg,
            'date': dt,
            'author': author,
        })
    return commits


def categorize(msg):
    """Classify commit by message content."""
    msg_lower = msg.lower()
    if 'v2: coeff' in msg_lower or 'fix' in msg_lower:
        return 'fix'
    if 'article' in msg_lower or 'wechat' in msg_lower or 'draft' in msg_lower:
        return 'article'
    if any(k in msg_lower for k in ['dse', 'experiment', 'sweep', 'baseline', 'chart']):
        return 'experiment'
    if 'v5' in msg_lower:
        return 'current'
    return 'experiment'


def get_phase(msg):
    """Extract phase label for key milestones."""
    msg_lower = msg.lower()
    if 'baseline' in msg_lower:
        return 'Phase 1\nBaseline'
    if '246 experiments' in msg_lower:
        return 'v1: 246 exp\n(const coeff)'
    if 'v2: coeff' in msg_lower:
        return 'RTL Fix\ncoeff->port'
    if '75 experiment' in msg_lower:
        return 'v2: 75 exp'
    if '110 experiment' in msg_lower or '110+' in msg_lower:
        return None
    if '162 experiment' in msg_lower:
        return 'v2: 162 exp'
    if '200+' in msg_lower and 'chart' not in msg_lower:
        return 'v2: 200+ exp'
    if 'liberty' in msg_lower:
        return 'v3: Sky130\nPPA metrics'
    if 'v3' in msg_lower or 'v4' in msg_lower:
        return None
    if 'v5' in msg_lower:
        return 'v5: 109 unique\n+new findings'
    return None


def plot_git_graph(commits, outdir):
    fig_height = max(10, len(commits) * 0.7 + 2)
    fig, ax = plt.subplots(figsize=(16, fig_height))
    ax.set_facecolor(PAL['bg'])
    fig.set_facecolor(PAL['bg'])

    x_line = 2.5       # x position of the main branch line
    x_hash = 1.0       # hash column
    x_msg = 4.2        # message column
    x_phase = 13.5     # phase label column
    msg_max_len = 55   # truncate long messages
    y_spacing = 0.75
    node_r = 0.18

    n = len(commits)

    # ── Draw main branch line ──
    y_top = (n - 1) * y_spacing + 0.5
    y_bot = -0.5
    ax.plot([x_line, x_line], [y_bot, y_top],
            color=PAL['line'], linewidth=3, alpha=0.35, zorder=1,
            solid_capstyle='round')

    # ── Draw commits ──
    color_map = {
        'experiment': PAL['node_exp'],
        'fix':        PAL['node_fix'],
        'article':    PAL['node_art'],
        'current':    PAL['node_cur'],
    }

    for i, c in enumerate(commits):
        y = i * y_spacing
        cat = categorize(c['msg'])
        color = color_map.get(cat, PAL['node'])
        is_last = (i == n - 1)

        # Node circle
        size = node_r * 1.4 if is_last else node_r
        circle = plt.Circle((x_line, y), size,
                            facecolor=color, edgecolor='white',
                            linewidth=2.5 if is_last else 1.5,
                            zorder=4)
        ax.add_patch(circle)

        # Current commit glow
        if is_last:
            glow = plt.Circle((x_line, y), size + 0.08,
                              facecolor='none', edgecolor=color,
                              linewidth=1.5, alpha=0.4, zorder=3)
            ax.add_patch(glow)

        # Hash
        ax.text(x_hash, y, c['hash'],
                fontsize=9, fontfamily='monospace',
                color=PAL['hash'], va='center', ha='right',
                fontweight='bold')

        # Commit message (truncate if too long)
        display_msg = c['msg']
        if len(display_msg) > msg_max_len:
            display_msg = display_msg[:msg_max_len - 1] + '\u2026'
        msg_color = PAL['text'] if cat != 'article' else PAL['node_art']
        msg_weight = 'bold' if is_last else 'normal'
        ax.text(x_msg, y, display_msg,
                fontsize=10 if is_last else 9,
                color=msg_color, va='center', ha='left',
                fontweight=msg_weight)

        # Time (right side, subtle)
        time_str = c['date'].strftime('%H:%M')
        ax.text(x_msg - 0.3, y - 0.25,
                time_str, fontsize=7, color=PAL['text2'],
                va='center', ha='left', alpha=0.5)

        # Phase label (milestone callout)
        phase = get_phase(c['msg'])
        if phase:
            # Draw callout line
            ax.plot([x_line + size + 0.1, x_phase - 0.3], [y, y],
                    color=color, linewidth=1, alpha=0.25,
                    linestyle='--', zorder=2)
            # Phase box
            bbox_props = dict(
                boxstyle='round,pad=0.4',
                facecolor=color, alpha=0.1,
                edgecolor=color, linewidth=1.2,
            )
            ax.text(x_phase, y, phase,
                    fontsize=8.5, color=color, va='center', ha='left',
                    fontweight='bold', bbox=bbox_props, zorder=5)

    # ── Branch label at top ──
    ax.text(x_line, y_top + 0.6, 'dse-campaign',
            fontsize=12, fontweight='bold', color=PAL['node'],
            ha='center', va='bottom',
            bbox=dict(boxstyle='round,pad=0.3', facecolor=PAL['tag_bg'],
                      edgecolor=PAL['tag_border'], linewidth=1.5))

    # ── Arrow at bottom (origin) ──
    ax.annotate('', xy=(x_line, y_bot + 0.1),
                xytext=(x_line, y_bot + 0.4),
                arrowprops=dict(arrowstyle='->', color=PAL['line'],
                               linewidth=2))

    # ── Legend ──
    legend_y = -1.5
    legend_items = [
        (PAL['node_exp'], 'DSE Experiment'),
        (PAL['node_fix'], 'RTL Fix / Refactor'),
        (PAL['node_art'], 'Article / Charts'),
        (PAL['node_cur'], 'Current (HEAD)'),
    ]
    for j, (color, label) in enumerate(legend_items):
        lx = 2 + j * 3.5
        circle = plt.Circle((lx, legend_y), 0.12,
                            facecolor=color, edgecolor='white',
                            linewidth=1.5, zorder=4)
        ax.add_patch(circle)
        ax.text(lx + 0.3, legend_y, label,
                fontsize=9, color=PAL['text'], va='center')

    # ── Title ──
    ax.text(8, y_top + 1.5,
            'IC DSE AutoResearch — Git History',
            fontsize=16, fontweight='bold', color=PAL['text'],
            ha='center', va='bottom')
    ax.text(8, y_top + 1.0,
            f'{n} commits  |  {commits[0]["date"].strftime("%Y-%m-%d")}',
            fontsize=10, color=PAL['text2'],
            ha='center', va='bottom')

    # ── Axis cleanup ──
    ax.set_xlim(0, 18)
    ax.set_ylim(legend_y - 0.8, y_top + 2.2)
    ax.set_aspect('equal')
    ax.axis('off')

    plt.tight_layout()
    out_path = os.path.join(outdir, 'git_graph.png')
    fig.savefig(out_path, dpi=180, bbox_inches='tight',
                facecolor=PAL['bg'], edgecolor='none')
    print(f"  Git graph saved to {out_path}")
    plt.close()


def main():
    commits = get_commits()
    if not commits:
        print("No commits found.")
        return
    outdir = os.path.join(PROJECT_ROOT, 'reports')
    os.makedirs(outdir, exist_ok=True)
    plot_git_graph(commits, outdir)


if __name__ == '__main__':
    main()

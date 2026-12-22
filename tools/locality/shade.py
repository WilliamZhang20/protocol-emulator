#!/usr/bin/env python3
"""Shade the die by which fabric cell (PE) owns each patch of placed logic.

    tools/locality/shade.py FINAL.def OUT.svg TECH.lef STDCELL.lef
    rsvg-convert OUT.svg -o OUT.png            # optional, for a PNG

Works on any stage's DEF (e.g. a CI run's final/def, or a local replay's
global-placement DEF). Also prints each switch-grid switch's offset from
its associated PE centroid or the mean of its four PEs.

Attribution is measure.py's (hierarchical names + net names + neighbour vote),
plus the switch-grid switches.  Colour encodes the cell's LOGICAL grid
position: hue = column, lightness = row, so a smooth physical gradient means
logical neighbours sit next to each other.  Opacity = the owner's share of
the bin's area.
"""
import colorsys
import math
import re
import sys
from pathlib import Path
from collections import defaultdict

sys.path.insert(0, str(Path(__file__).resolve().parent))
import measure as M  # noqa: E402

SW = re.compile(r'^fabric\.fabric\.switch_\\\[(\d+)\\\]')
_orig = M.group_of


def group_of(name):
    m = SW.match(name)
    if m:
        return f'sw{int(m.group(1))}'
    return _orig(name)


M.group_of = group_of
ROWS, COLS = M.ROWS, M.COLS
FIXED = {'fabric.memory': '#5a5a5a', 'store': '#9a8c6a', 'host': '#6a8c9a',
         'edge_io': '#b07ab0', 'fabric.soc': '#c8c8c8', 'fabric.wordnet': '#a0a0a0'}


def cell_colour(c):
    r, col = divmod(c, COLS)
    h = col / COLS
    light = (0.38, 0.55, 0.72)[r]
    rr, gg, bb = colorsys.hls_to_rgb(h, light, 0.85)
    return '#%02x%02x%02x' % (int(rr * 255), int(gg * 255), int(bb * 255))


def colour(g, pos):
    if g.startswith('cell'):
        return cell_colour(pos[int(g[4:])])
    if g.startswith('sw'):
        return '#303030'
    return FIXED.get(g)


def main():
    deffile, out, lefs = sys.argv[1], sys.argv[2], sys.argv[3:]
    size = M.read_lef(lefs)
    die, comps, nets = M.read_def(deffile)
    pos = M.positions(nets)
    grid15 = pos != tuple(range(ROWS * COLS))
    seed = {n: g for n, g in ((n, group_of(n)) for n in comps) if g != 'flow'}
    for net, _i, drivers in nets:
        g = group_of(net)
        if g != 'flow':
            for d in drivers:
                if d not in seed and not M.REPAIR.match(d):
                    seed[d] = g
    label = M.attribute(comps, nets, seed)

    NX = 240
    bw = die[0] / NX
    NY = max(1, round(die[1] / bw))
    bh = die[1] / NY
    bins = defaultdict(lambda: defaultdict(float))
    cent = defaultdict(lambda: [0.0, 0.0, 0.0])
    for name, (master, x, y) in comps.items():
        if 'fill' in master.lower() or 'decap' in master.lower() or 'tap' in master.lower():
            continue
        a = size.get(master, 0.0)
        if not a:
            continue
        g = label.get(name, 'flow')
        bins[(min(NX - 1, int(x // bw)), min(NY - 1, int(y // bh)))][g] += a
        c = cent[g]
        c[0] += x * a
        c[1] += y * a
        c[2] += a

    S = 1000 / die[0]          # px per um
    W, H = die[0] * S, die[1] * S
    LEG = 300
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W + LEG + 40:.0f}" height="{H + 60:.0f}" '
         f'font-family="sans-serif">',
         f'<rect width="100%" height="100%" fill="white"/>',
         f'<g transform="translate(20,40)">',
         f'<rect width="{W:.1f}" height="{H:.1f}" fill="#f4f4f4" stroke="black"/>']
    for (i, j), gs in bins.items():
        tot = sum(gs.values())
        g, a = max(gs.items(), key=lambda t: t[1])
        col = colour(g, pos)
        if col is None:
            continue
        op = 0.25 + 0.75 * a / tot
        o.append(f'<rect x="{i * bw * S:.2f}" y="{H - (j + 1) * bh * S:.2f}" width="{bw * S + .3:.2f}" '
                 f'height="{bh * S + .3:.2f}" fill="{col}" fill-opacity="{op:.2f}"/>')
    # centroid labels
    for g, (sx, sy, sa) in cent.items():
        if not (g.startswith('cell') or g.startswith('sw')) or not sa:
            continue
        cx, cy = sx / sa * S, H - sy / sa * S
        if g.startswith('cell'):
            c = int(g[4:])
            txt = f'{c}'
            o.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="13" fill="white" stroke="black"/>'
                     f'<text x="{cx:.1f}" y="{cy + 5:.1f}" text-anchor="middle" font-size="14" '
                     f'font-weight="bold">{txt}</text>')
        else:
            o.append(f'<rect x="{cx - 14:.1f}" y="{cy - 9:.1f}" width="28" height="18" fill="black"/>'
                     f'<text x="{cx:.1f}" y="{cy + 5:.1f}" text-anchor="middle" font-size="12" '
                     f'fill="white">{g.upper()}</text>')
    o.append(f'<text x="0" y="-12" font-size="16">Physical die {die[0]:.0f} x {die[1]:.0f} um: '
             f'colour = PE logical position (hue = column, shade = row); circles = PE centroids; '
             f'SW = switch centroids</text>')
    # legend: the logical grid
    lx, cs = W + 30, 50
    o.append(f'<text x="{lx}" y="14" font-size="15">Logical 3x5 grid</text>')
    for c in range(ROWS * COLS):
        r, col = divmod(pos[c], COLS)
        x, y = lx + col * cs, 24 + r * cs
        o.append(f'<rect x="{x}" y="{y}" width="{cs - 4}" height="{cs - 4}" fill="{cell_colour(pos[c])}"/>'
                 f'<text x="{x + (cs - 4) / 2}" y="{y + cs / 2 + 2}" text-anchor="middle" font-size="15" '
                 f'font-weight="bold">{c}</text>')
    y = 24 + ROWS * cs + 20
    for g, col in [('switch', '#303030')] + list(FIXED.items()):
        o.append(f'<rect x="{lx}" y="{y}" width="16" height="16" fill="{col}"/>'
                 f'<text x="{lx + 24}" y="{y + 13}" font-size="13">{g}</text>')
        y += 22
    o.append(f'<text x="{lx}" y="{y + 10}" font-size="12">opacity = owner share of bin</text>')
    o.append('</g></svg>')
    open(out, 'w').write('\n'.join(o))
    C = {g: (v[0] / v[2], v[1] / v[2]) for g, v in cent.items() if v[2]}
    ds = []
    for g in range(15 if grid15 else (ROWS - 1) * (COLS - 1)):
        r, c = divmod(g, COLS - 1)
        pes = [f'cell{k:02d}' for k in (r * COLS + c, r * COLS + c + 1, (r + 1) * COLS + c, (r + 1) * COLS + c + 1)]
        if grid15:
            pes = [f"cell{pos.index(g):02d}"]
        if f'sw{g}' not in C or not all(p in C for p in pes):
            continue
        jx = sum(C[p][0] for p in pes) / len(pes)
        jy = sum(C[p][1] for p in pes) / len(pes)
        d = math.hypot(C[f'sw{g}'][0] - jx, C[f'sw{g}'][1] - jy)
        ds.append(d)
        print(f'sw{g}: at ({C[f"sw{g}"][0]:5.0f},{C[f"sw{g}"][1]:4.0f}), PE centre ({jx:5.0f},{jy:4.0f}), off by {d:4.0f} um')
    if ds:
        print(f'switch offset from its PEs: mean {sum(ds) / len(ds):.0f} um, max {max(ds):.0f} um')


if __name__ == '__main__':
    main()

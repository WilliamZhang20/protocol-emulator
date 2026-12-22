#!/usr/bin/env python3
"""Physical locality of the fabric on a placed design (goal 3 baseline).

    measure.py FINAL.def LEF... [--json OUT]

Groups every placed instance by its RTL hierarchy (synthesis keeps it in the
names): fabric cell c (`fabric.fabric.cells[c]`), the configuration store,
the host interface, the word network / streams, and instances the flow added
(buffers, fill, taps). For each group: instance count and area, centroid,
bounding box, spread (rms distance from the centroid over the radius of a
disk of the same area: 1 is a compact blob), and for the fabric:

  - purity: the die cut into bins; each bin's area-dominant group's share,
    area-weighted (1: tiles never interleave);
  - logical vs physical: the Spearman correlation between grid distance and
    centroid distance over all cell pairs, and the centroid distance of
    grid neighbours vs the rest;
  - nets between groups: count and half-perimeter wire length, and every
    net with more than 64 pins (broadcasts) with its span.
"""
import json
import math
import re
import sys
from collections import defaultdict

ROWS, COLS = 3, 5
CELL = re.compile(r'^fabric\.fabric\.cells\\\[(\d+)\\\]')
EDGE = re.compile(r'^fabric\.fabric\.edge_')       # edge io units (RTL exp/edge-io)


def positions(nets):
    # Switches 8..14 only exist in the one-router-per-cell topology.
    if any(re.search(r'switch_\[(?:[89]|1[0-4])\]', name.replace('\\', ''))
           for name, _, _ in nets):
        return (0, 1, 6, 7, 3, 2, 10, 11, 5, 8, 4, 13, 12, 9, 14)
    return tuple(range(ROWS * COLS))


def group_of(name):
    m = CELL.match(name)
    if m:
        return f'cell{int(m.group(1)):02d}'
    if EDGE.match(name):
        return 'edge_io'
    top = name.split('.')[0].replace('\\', '')
    if top == 'fabric':
        part = name.split('.')[1].replace('\\', '') if '.' in name else 'fabric'
        part = re.sub(r'\[.*', '', part)
        return 'fabric.memory' if part == 'memory' else 'fabric.wordnet' if part.startswith(('word', 'wnet')) else 'fabric.soc'
    if top in ('store', 'host'):
        return top
    return 'flow'


REPAIR = re.compile(r'^(fanout|hold|wire|max_length|max_cap|max_slew|clkbuf|clkload|ANTENNA|split|rebuffer|delaybuf)')


def attribute(comps, nets, seed, max_pins=32, rounds=40):
    """Label every instance with a group by connectivity: seeds keep their
    group; each other instance takes the group with the largest vote among
    its neighbours over nets of at most max_pins pins (weight 1/(pins-1))."""
    adj = defaultdict(list)
    for _name, insts, _drv in nets:
        k = len(insts)
        if k < 2 or k > max_pins:
            continue
        w = 1.0 / (k - 1)
        for i in insts:
            for j in insts:
                if i != j:
                    adj[i].append((j, w))
    label = dict(seed)
    free = [n for n in comps if n not in seed]
    for _ in range(rounds):
        changed = 0
        for n in free:
            votes = defaultdict(float)
            for j, w in adj.get(n, ()):
                g = label.get(j)
                if g:
                    votes[g] += w
            if votes:
                g = max(votes, key=votes.get)
                if label.get(n) != g:
                    label[n] = g
                    changed += 1
        if not changed:
            break
    return label


OUT_PINS = {'Q', 'Q_N', 'Y', 'X', 'Z', 'ZN', 'L_HI', 'L_LO'}


def read_lef(paths):
    size = {}
    for p in paths:
        macro = None
        for line in open(p, errors='replace'):
            t = line.split()
            if not t:
                continue
            if t[0] == 'MACRO':
                macro = t[1]
            elif t[0] == 'SIZE' and macro:
                size[macro] = float(t[1]) * float(t[3])
    return size


def read_def(path):
    comps, nets = {}, []
    unit = 1000.0
    die = None
    section = None
    cur = None
    conn = False
    with open(path) as f:
        for line in f:
            s = line.strip()
            if s.startswith('UNITS DISTANCE'):
                unit = float(s.split()[3])
            elif s.startswith('DIEAREA'):
                n = [float(x) for x in re.findall(r'-?\d+', s)]
                die = (n[2] / unit, n[3] / unit)
            elif s.startswith('COMPONENTS'):
                section = 'c'
            elif s.startswith('NETS') or s.startswith('SPECIALNETS'):
                section = 'n' if s.startswith('NETS') else 's'
            elif s.startswith('END '):
                section = None
            elif section == 'c' and s.startswith('- '):
                m = re.match(r'- (\S+) (\S+) .*?(?:PLACED|FIXED) \( (-?\d+) (-?\d+) \)', s)
                if m:
                    comps[m.group(1)] = (m.group(2), int(m.group(3)) / unit, int(m.group(4)) / unit)
            elif section == 'n':
                if s.startswith('- '):
                    cur = [s.split()[1], [], []]
                    nets.append(cur)
                    s = s[len(cur[0]) + 2:]
                    conn = True
                if cur is not None and conn:
                    head = s.split('+')[0]
                    for inst, pin in re.findall(r'\( (\S+) (\S+) \)', head):
                        if inst not in ('PIN', '*'):
                            cur[1].append(inst)
                            if pin in OUT_PINS:
                                cur[2].append(inst)
                    if '+' in s:
                        conn = False
                if s.endswith(';'):
                    cur = None
    return die, comps, nets


def spearman(a, b):
    def rank(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2
            i = j + 1
        return r
    ra, rb = rank(a), rank(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    return cov / math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb))


def main():
    args = sys.argv[1:]
    out_json = None
    if '--json' in args:
        i = args.index('--json')
        out_json = args[i + 1]
        del args[i:i + 2]
    deffile, lefs = args[0], args[1:]
    size = read_lef(lefs)
    die, comps, nets = read_def(deffile)
    groups = defaultdict(list)
    missing = set()
    named = {n: group_of(n) for n in comps}
    seed = {n: g for n, g in named.items() if g != 'flow'}
    # Synthesis renames instances but keeps hierarchical net names: the
    # driver of a net named after a tile belongs to that tile.
    for net, _insts, drivers in nets:
        g = group_of(net)
        if g != 'flow':
            for d in drivers:
                if d not in seed and not REPAIR.match(d):
                    seed[d] = g
    label = attribute(comps, nets, seed)
    repair = defaultdict(float)
    for name, (master, x, y) in comps.items():
        a = size.get(master)
        if a is None:
            missing.add(master)
            a = 0.0
        if master.startswith(('sg13cmos5l_fill', 'sg13cmos5l_decap', 'FILL', 'TAP')) or 'fill' in master.lower():
            continue
        g = label.get(name, 'unattributed')
        if REPAIR.match(name):
            repair[g] += a
        groups[g].append((x, y, a))
    stats = {}
    for g, items in sorted(groups.items()):
        area = sum(a for _, _, a in items)
        if area == 0:
            continue
        cx = sum(x * a for x, _, a in items) / area
        cy = sum(y * a for _, y, a in items) / area
        rms = math.sqrt(sum(((x - cx) ** 2 + (y - cy) ** 2) * a for x, y, a in items) / area)
        xs = [x for x, _, _ in items]
        ys = [y for _, y, _ in items]
        stats[g] = dict(n=len(items), area=area, repair_area=repair.get(g, 0.0), cx=cx, cy=cy, rms=rms,
                        spread=rms / math.sqrt(area / math.pi) / math.sqrt(0.5),
                        bbox=(min(xs), min(ys), max(xs), max(ys)))
    # purity over bins of ~ (die / 60) x (die / 25)
    bx, by = die[0] / 60, die[1] / 25
    bins = defaultdict(lambda: defaultdict(float))
    for g, items in groups.items():
        if not g.startswith('cell'):
            continue
        for x, y, a in items:
            bins[(int(x // bx), int(y // by))][g] += a
    tot = sum(sum(b.values()) for b in bins.values())
    purity = sum(max(b.values()) for b in bins.values()) / tot
    pos = positions(nets)
    # logical vs physical
    cells = [f'cell{c:02d}' for c in range(ROWS * COLS) if f'cell{c:02d}' in stats]
    pairs_l, pairs_p, nb, far = [], [], [], []
    for i, a in enumerate(cells):
        for b in cells[i + 1:]:
            ia, ib = pos[int(a[4:])], pos[int(b[4:])]
            dl = abs(ia // COLS - ib // COLS) + abs(ia % COLS - ib % COLS)
            dp = math.hypot(stats[a]['cx'] - stats[b]['cx'], stats[a]['cy'] - stats[b]['cy'])
            pairs_l.append(dl)
            pairs_p.append(dp)
            (nb if dl == 1 else far).append(dp)
    rho = spearman(pairs_l, pairs_p)
    # nets between groups
    inst_group = {n: label.get(n, 'unattributed') for n in comps}
    pos = {n: (x, y) for n, (_, x, y) in comps.items()}
    inter = defaultdict(lambda: [0, 0.0])
    broadcasts = []
    for name, insts, _drv in nets:
        if len(insts) < 2:
            continue
        gs = {inst_group.get(i, 'flow') for i in insts}
        xs = [pos[i][0] for i in insts if i in pos]
        ys = [pos[i][1] for i in insts if i in pos]
        hp = (max(xs) - min(xs)) + (max(ys) - min(ys)) if xs else 0.0
        cg = sorted(g for g in gs if g.startswith('cell'))
        if len(cg) >= 2:
            key = 'cell-cell'
        elif cg and len(gs - {'unattributed'}) >= 2:
            other = sorted(g for g in gs if not g.startswith('cell') and g != 'unattributed')
            key = 'cell-' + '+'.join(other)
        else:
            key = 'internal'
        inter[key][0] += 1
        inter[key][1] += hp
        if len(insts) > 64:
            broadcasts.append((name, len(insts), hp, len(cg)))
    res = dict(die_um=die, groups=stats, purity=purity, spearman_grid_vs_centroid=rho,
               neighbour_centroid_um=sum(nb) / len(nb), other_centroid_um=sum(far) / len(far),
               nets={k: dict(count=v[0], hpwl_um=v[1]) for k, v in inter.items()},
               broadcasts=sorted(broadcasts, key=lambda t: -t[1])[:30],
               masters_without_lef=sorted(missing), seeds=len(seed))
    if out_json:
        json.dump(res, open(out_json, 'w'), indent=1)
    p = print
    p(f'die {die[0]:.0f} x {die[1]:.0f} um; seeds {res["seeds"]} of {len(comps)} instances')
    p(f"{'group':22s} {'n':>6s} {'area um2':>10s} {'repair':>7s} {'centroid':>16s} {'spread':>6s}  bbox")
    for g, s in stats.items():
        b = s['bbox']
        p(f"{g:22s} {s['n']:6d} {s['area']:10.0f} {s['repair_area']:7.0f} ({s['cx']:6.0f},{s['cy']:5.0f}) {s['spread']:6.2f}  "
          f"({b[0]:.0f},{b[1]:.0f})-({b[2]:.0f},{b[3]:.0f})")
    p(f'purity (fabric cells, bins {bx:.0f} x {by:.0f} um): {purity:.3f}')
    p(f'Spearman(grid distance, centroid distance): {rho:.3f}')
    p(f'centroid distance: grid neighbours {res["neighbour_centroid_um"]:.0f} um, others {res["other_centroid_um"]:.0f} um')
    for k, v in res['nets'].items():
        p(f"nets {k:10s} {v['count']:7d}  HPWL {v['hpwl_um'] / 1e3:9.1f} mm")
    p('largest nets (>64 pins): name, pins, HPWL um, fabric cells touched')
    for t in res['broadcasts'][:12]:
        p(f'  {t[0][:70]:70s} {t[1]:5d} {t[2]:7.0f} {t[3]:3d}')
    # physical map: logical cell numbers at their centroids
    W, H = 86, 18
    canvas = [[' '] * W for _ in range(H)]
    for g, st in stats.items():
        if g.startswith('cell'):
            x = min(W - 2, int(st['cx'] / die[0] * W))
            y = H - 1 - min(H - 1, int(st['cy'] / die[1] * H))
            for k, ch in enumerate(g[4:]):
                canvas[y][min(W - 1, x + k)] = ch
    p('centroids (logical cell numbers; row 0 = cells 0-4 ... on the logical grid):')
    p('+' + '-' * W + '+')
    for row in canvas:
        p('|' + ''.join(row) + '|')
    p('+' + '-' * W + '+')
    if missing:
        p(f'(no LEF size for {len(missing)} masters, counted as 0 area: {sorted(missing)[:5]})')


if __name__ == '__main__':
    main()

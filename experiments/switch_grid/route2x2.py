"""Strict 2x2 switch grid: route every compiled rev D program's PE-to-PE
connections, at the same placement, over switches at the 4x6 intersections.

Model
- Switch (i, j), i = 0..3, j = 0..5. PE (r, c) touches switches (r, c), (r, c+1),
  (r+1, c), (r+1, c+1) and nothing else.
- Every switch has directional output tracks E/W/N/S, T each (none off-grid).
  A track lands at the neighbour switch.
- E/W track mux: locals of the switch's PEs + the T same-direction tracks
  arriving (straight).  N/S track mux: locals + straight + the 2T E/W tracks
  arriving (turn X->Y only).  => no combinational loop by construction.
- A PE sink reads any output track of its 4 corner switches (plus, as today,
  edge io pin events directly, and constants).
- Edge io pad sinks keep their own select of any grid local (edge block).
A net = one local of one PE -> all sink cells that read it. Routed as a tree
(fanout free), negotiated congestion (PathFinder), capacity T per track.
"""
import heapq, collections, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import decode as D

ROWS, COLS = 3, 5
SR, SC = ROWS + 1, COLS + 1
DIRS = {'E': (0, 1), 'W': (0, -1), 'N': (-1, 0), 'S': (1, 0)}

def corners(cell):
    r, c = divmod(cell, COLS)
    return [(r, c), (r, c + 1), (r + 1, c), (r + 1, c + 1)]

def pes_at(s):
    i, j = s
    return [5 * r + c for r in (i - 1, i) for c in (j - 1, j) if 0 <= r < ROWS and 0 <= c < COLS]

def land(s, d):
    di, dj = DIRS[d]
    t = (s[0] + di, s[1] + dj)
    return t if 0 <= t[0] < SR and 0 <= t[1] < SC else None

NODES = [((i, j), d) for i in range(SR) for j in range(SC) for d in DIRS if land((i, j), d)]

def succ(node):
    s, d = node
    t = land(s, d)
    out = []
    if land(t, d): out.append((t, d))
    if d in 'EW':
        for d2 in 'NS':
            if land(t, d2): out.append((t, d2))
    return out

def nets_of(conns):
    nets = collections.defaultdict(set)
    for c, s, k, x, l in conns:
        if k in ('local', 'wire') and x != c:
            nets[(x, l)].add(c)
        elif k in ('local', 'wire'):
            nets[(x, l)].add(c)     # self loop: still through a switch now
    return nets

def route(nets, T, iters=60):
    hist = collections.Counter()
    for it in range(iters):
        use = collections.Counter(); trees = {}
        pres = 0.5 * (1.6 ** it)
        for (src, l), sinks in sorted(nets.items(), key=lambda kv: -len(kv[1])):
            tree = set(); todo = set(sinks); paths = []
            src_sw = set(corners(src))
            while todo:
                # multi-source Dijkstra from the tree and fresh injections
                pq = []; best = {}; prev = {}
                def cost(n):
                    over = max(0, use[n] + 1 - T)
                    return (1 + hist[n]) * (1 + pres * over)
                for n in NODES:
                    if n[0] in src_sw and n not in tree:
                        c0 = cost(n); best[n] = c0; prev[n] = None; heapq.heappush(pq, (c0, n))
                for n in tree:
                    best[n] = 0; prev[n] = None; heapq.heappush(pq, (0, n))
                hit = None
                while pq:
                    c0, n = heapq.heappop(pq)
                    if c0 > best.get(n, 1e18): continue
                    done = [k for k in todo if n[0] in corners(k)]
                    if done: hit = (n, done); break
                    for m in succ(n):
                        c1 = c0 + (0 if m in tree else cost(m))
                        if c1 < best.get(m, 1e18):
                            best[m] = c1; prev[m] = n; heapq.heappush(pq, (c1, m))
                if hit is None: return None
                n, done = hit
                while n is not None and n not in tree:
                    tree.add(n); use[n] += 1; n = prev[n]
                todo -= set(done)
                # all other sinks already adjacent to the tree
                for k in list(todo):
                    if any(t[0] in corners(k) for t in tree): todo.discard(k)
            trees[(src, l)] = tree
        over = [n for n in use if use[n] > T]
        if not over:
            return trees, use, it
        for n in over: hist[n] += use[n] - T
    return None

def depth(tree, src):
    # longest root->leaf track chain (combinational hops)
    src_sw = set(corners(src))
    roots = [n for n in tree if n[0] in src_sw and not any(n in succ(m) for m in tree)]
    best = 0
    def walk(n, d):
        nonlocal best
        best = max(best, d)
        for m in succ(n):
            if m in tree: walk(m, d + 1)
    for r in roots: walk(r, 1)
    return best

if __name__ == '__main__':
    root = Path('/home/wzhang20/Documents/pe-edgeio-c/experiments/grid_fabric/reorg')
    stems = sorted(str(p)[:-4] for d in ('compiled', 'compiled_nibble') for p in (root / d).glob('*.mesh_3x5_edgeio_d.hex'))
    out = {}
    for T in (1, 2, 3):
        ok = fail = 0; maxd = collections.Counter(); peak = collections.Counter(); failed = []
        for st in stems:
            nets = nets_of(D.decode(D.load(st)))
            r = route(nets, T)
            name = Path(st).name.split('.')[0]
            if r is None: fail += 1; failed.append(name); continue
            trees, use, it = r; ok += 1
            maxd[max([depth(t, k[0]) for k, t in trees.items()] or [0])] += 1
            peak[max(use.values() or [0])] += 1
        print(f'T={T}: routed {ok}/{ok+fail}  max hops per program {sorted(maxd.items())}  peak track use {sorted(peak.items())}')
        if failed: print('   failed:', failed)
        out[T] = dict(ok=ok, fail=fail, failed=failed, maxd=dict(maxd))
    json.dump(out, open(Path(__file__).with_name('route2x2.json'), 'w'), indent=1)

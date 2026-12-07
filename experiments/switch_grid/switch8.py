"""Strict 2x2 with switches only at the 8 interior intersections (today's
window positions, switch (i, j), i = 1..2, j = 1..4). A PE touches only the
switches at its corners that exist: corner PEs 1, edge PEs 2, PEs 6-8 four.
Switches link to neighbour switches (E/W/N/S tracks, X-then-Y turns, no
U-turns). Each switch also has P PE-facing outputs (inputs: its PEs' locals
and every arriving track) read only by its own PEs. Sinks read every output
of their switches; edge io events stay direct, as today."""
import collections, math, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import decode as D, route2x2 as R, routeP as P

INTERIOR = {(i, j) for i in (1, 2) for j in (1, 2, 3, 4)}
full_corners = R.corners
def land(s, d):
    di, dj = R.DIRS[d]; t = (s[0] + di, s[1] + dj)
    return t if t in INTERIOR else None
def corners(cell): return [s for s in full_corners(cell) if s in INTERIOR]
def succ(n):
    if n[1] == 'L': return []
    s, d = n; t = land(s, d); out = [(t, 'L')]
    if land(t, d): out.append((t, d))
    if d in 'EW':
        out += [(t, d2) for d2 in 'NS' if land(t, d2)]
    return out
R.land, R.corners, R.succ = land, corners, succ
TRACKS = [(s, d) for s in sorted(INTERIOR) for d in R.DIRS if land(s, d)]
LN = [(s, 'L') for s in sorted(INTERIOR)]

A_IN, A_LAT = 12.5, 30.84
def mux(n): return n * A_IN + math.ceil(math.log2(max(n, 2))) * A_LAT
def area(th, tv, p):
    cap = lambda d: th if d in 'EW' else tv
    pred = collections.defaultdict(int)
    for n in TRACKS:
        for m in succ(n): pred[m] += cap(n[1])
    tot = sum(cap(n[1]) * mux(4 * len(R.pes_at(n[0])) + pred[n] + 1) for n in TRACKS)
    tot += sum(p * mux(4 * len(R.pes_at(s)) + pred[(s, 'L')] + 1) for s, _ in LN)
    widths = []
    for c in range(15):
        w = sum(cap(d) for s in corners(c) for d in R.DIRS if land(s, d)) + p * len(corners(c)) + 14
        widths.append(w); tot += D.NSINK[D.KIND[c]] * mux(w)
    return tot, widths

if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1] / 'grid_fabric/reorg'
    stems = sorted(str(p)[:-4] for d in ('compiled', 'compiled_nibble') for p in (root / d).glob('*.mesh_3x5_edgeio_d.hex'))
    for th, tv, p in [(1, 1, 2), (1, 1, 3), (1, 1, 4), (2, 1, 2), (2, 1, 3), (2, 1, 4), (2, 2, 4), (3, 2, 4), (2, 2, 6)]:
        cap = lambda n: p if n[1] == 'L' else (th if n[1] in 'EW' else tv)
        R.NODES = TRACKS + LN
        ok, failed, maxd = 0, [], collections.Counter()
        for st in stems:
            r = P.route(R.nets_of(D.decode(D.load(st))), cap)
            if r is None: failed.append(Path(st).name.split('.')[0]); continue
            ok += 1; maxd[max((R.depth(t, k[0]) for k, t in r.items()), default=0)] += 1
        a, w = area(th, tv, p)
        print(f'T_h={th} T_v={tv} P={p}: routed {ok}/{len(stems)} max hops {sorted(maxd.items())} '
              f'area {a/1000:.0f}k ({a/67121-1:+.0%}) sink widths {min(w)}-{max(w)} failed {sorted(set(failed))}', flush=True)

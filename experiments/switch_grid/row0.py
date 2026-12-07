import collections, math
from pathlib import Path
import decode as D, route2x2 as R, switch8 as S, routeP as P
root = Path(__file__).resolve().parents[1] / 'grid_fabric/reorg'
R.NODES = S.TRACKS + S.LN
stems = sorted(str(p)[:-4] for d in ('compiled', 'compiled_nibble') for p in (root / d).glob('*.mesh_3x5_edgeio_d.hex'))
def mk(th0, p0, th=2, tv=2, p=4):
    return lambda n: (p0 if n[0][0] == 1 else p) if n[1] == 'L' else ((th0 if n[0][0] == 1 else th) if n[1] in 'EW' else tv)
def area(cap):
    A_IN, A_LAT = 12.5, 30.84
    mux = lambda n: n * A_IN + math.ceil(math.log2(max(n, 2))) * A_LAT
    pred = collections.defaultdict(int)
    for n in S.TRACKS:
        for m in R.succ(n): pred[m] += cap(n)
    tot = sum(cap(n) * mux(4 * len(R.pes_at(n[0])) + pred[n] + 1) for n in S.TRACKS + S.LN)
    for c in range(15):
        w = sum(cap((s, d)) for s in R.corners(c) for d in list(R.DIRS) + ['L'] if d == 'L' or S.land(s, d)) + 14
        tot += D.NSINK[D.KIND[c]] * mux(w)
    return tot
for th0, p0 in [(3, 5), (3, 6)]:
    cap = mk(th0, p0)
    fails = [Path(s).parent.name + '/' + Path(s).name.split('.')[0] for s in stems
             if P.route(R.nets_of(D.decode(D.load(s))), cap, iters=150) is None]
    print(f'row0 T_h={th0} P={p0}, row1 2/2/4: fails {fails} area {area(cap)/1000:.0f}k ({area(cap)/67121-1:+.0%})', flush=True)

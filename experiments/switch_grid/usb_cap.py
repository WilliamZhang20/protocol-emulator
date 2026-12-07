import sys, collections
from pathlib import Path
import decode as D, route2x2 as R, switch8 as S, routeP as P
root = Path(__file__).resolve().parents[1] / 'grid_fabric/reorg'
R.NODES = S.TRACKS + S.LN
stems = [str(root / d / 'usb.mesh_3x5_edgeio_d') for d in ('compiled', 'compiled_nibble')]
for th, tv, p, it in [(2,2,4,300), (2,2,6,200), (3,2,4,200), (3,2,6,200), (3,3,6,200), (4,2,4,200), (4,4,8,100)]:
    cap = lambda n: p if n[1] == 'L' else (th if n[1] in 'EW' else tv)
    res = [P.route(R.nets_of(D.decode(D.load(s))), cap, iters=it) is not None for s in stems]
    a, w = S.area(th, tv, p)
    print(th, tv, p, it, res, f'area {a/1000:.0f}k ({a/67121-1:+.0%})', flush=True)

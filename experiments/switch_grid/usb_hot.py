import collections, heapq
from pathlib import Path
import decode as D, route2x2 as R, switch8 as S, routeP as P
root = Path(__file__).resolve().parents[1] / 'grid_fabric/reorg'
R.NODES = S.TRACKS + S.LN
stems = [str(root / d / 'usb.mesh_3x5_edgeio_d') for d in ('compiled', 'compiled_nibble')]
# usage at the routable (3,2,6) point: where is capacity above (2,2,4) actually used?
cap = lambda n: 6 if n[1] == 'L' else (3 if n[1] in 'EW' else 2)
for s in stems:
    trees = P.route(R.nets_of(D.decode(D.load(s))), cap, iters=200)
    use = collections.Counter(n for t in trees.values() for n in t)
    print(Path(s).parent.name, 'over 2/2/4:', sorted((n, u) for n, u in use.items() if u > (4 if n[1] == 'L' else 2)))

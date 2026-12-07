"""Turn-model variants on the strict 2x2 grid (T=1, P=0):
 xy        : X then Y only (E/W -> N/S turns)
 westfirst : every turn except N->W and S->W, no U-turns (Glass-Ni turn model:
             the track dependency graph is acyclic, so no combinational loop)
 hv2       : xy turns, 2 horizontal tracks, 1 vertical
Checks acyclicity of the track graph for each."""
import collections, math
import decode as D, route2x2 as R, routeP as P
from pathlib import Path
OPP = {'E': 'W', 'W': 'E', 'N': 'S', 'S': 'N'}
def make_succ(model):
    def succ(n):
        s, d = n; t = R.land(s, d); out = []
        for d2 in R.DIRS:
            if not R.land(t, d2) or d2 == OPP[d]: continue
            if d2 == d: out.append((t, d2)); continue
            if model in ('xy', 'hv2') and not (d in 'EW' and d2 in 'NS'): continue
            if model == 'westfirst' and d in 'NS' and d2 == 'W': continue
            out.append((t, d2))
        return out
    return succ
def acyclic(succ):
    indeg = collections.Counter(m for n in R.NODES for m in succ(n))
    q = [n for n in R.NODES if not indeg[n]]; seen = 0
    while q:
        n = q.pop(); seen += 1
        for m in succ(n):
            indeg[m] -= 1
            if not indeg[m]: q.append(m)
    return seen == len(R.NODES)
root = Path('/home/wzhang20/Documents/pe-edgeio-c/experiments/grid_fabric/reorg')
stems = sorted(str(p)[:-4] for d in ('compiled', 'compiled_nibble') for p in (root / d).glob('*.mesh_3x5_edgeio_d.hex'))
for model in ('xy', 'westfirst', 'hv2'):
    succ = make_succ(model); R.succ = succ
    cap = (lambda n: 2 if n[1] in 'EW' else 1) if model == 'hv2' else (lambda n: 1)
    ok, failed, maxd = 0, [], collections.Counter()
    for st in stems:
        r = P.route(R.nets_of(D.decode(D.load(st))), cap)
        if r is None: failed.append(Path(st).name.split('.')[0]); continue
        ok += 1; maxd[max((R.depth(t, k[0]) for k, t in r.items()), default=0)] += 1
    # mux widths: track inputs = PE locals + predecessors
    pred = collections.Counter(m for n in R.NODES for m in succ(n))
    widths = [4 * len(R.pes_at(n[0])) + pred[n] * (2 if model == 'hv2' else 1) + 1 for n in R.NODES]
    print(f'{model:10s} acyclic={acyclic(succ)} routed {ok}/{len(stems)} failed {failed} max hops {sorted(maxd.items())} track mux width max {max(widths)}')

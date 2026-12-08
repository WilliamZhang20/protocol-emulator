import random, collections, sys
from pathlib import Path
import switch8 as S, decode as D, route2x2 as R, routeP as P
root = Path(__file__).resolve().parents[1] / 'grid_fabric/reorg'
kinds = collections.defaultdict(list)
for c in range(15): kinds[D.KIND[c]].append(c)
R.NODES = S.TRACKS + S.LN
for th, tv, p in ((2, 1, 3), (2, 2, 4), (3, 2, 4)):
    cap = lambda n: p if n[1] == 'L' else (th if n[1] in 'EW' else tv)
    for st in [str(x)[:-4] for d in ('compiled', 'compiled_nibble') for x in (root/d).glob('usb.mesh_3x5_edgeio_d.hex')]:
        nets = R.nets_of(D.decode(D.load(st))); rng = random.Random(2); found = None
        for trial in range(150):
            perm = {c: c for c in range(15)}
            if trial:
                for k, cs in kinds.items():
                    sh = cs[:]; rng.shuffle(sh); perm.update(zip(cs, sh))
            pn = collections.defaultdict(set)
            for (s, l), ks in nets.items(): pn[(perm[s], l)] |= {perm[k] for k in ks}
            if P.route(pn, cap, iters=30): found = trial; break
        print(th, tv, p, Path(st).parent.name, 'routes after re-placement trial', found, flush=True)

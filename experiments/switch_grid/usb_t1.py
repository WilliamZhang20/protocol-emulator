import random, collections, decode as D, route2x2 as R
from pathlib import Path
root = Path('/home/wzhang20/Documents/pe-edgeio-c/experiments/grid_fabric/reorg')
stems = [str(p)[:-4] for d in ('compiled','compiled_nibble') for p in (root/d).glob('usb.mesh_3x5_edgeio_d.hex')]
kinds = collections.defaultdict(list)
for c in range(15): kinds[D.KIND[c]].append(c)
for st in stems:
    nets = R.nets_of(D.decode(D.load(st)))
    used = sorted({k[0] for k in nets} | {s for v in nets.values() for s in v})
    print(Path(st).parent.name, 'nets', len(nets), 'cells used', used)
    rng = random.Random(1); found = None
    for trial in range(300):
        perm = {}
        for k, cs in kinds.items():
            sh = cs[:]; rng.shuffle(sh); perm.update(zip(cs, sh))
        if trial == 0: perm = {c: c for c in range(15)}
        pn = collections.defaultdict(set)
        for (s, l), ks in nets.items(): pn[(perm[s], l)] |= {perm[k] for k in ks}
        r = R.route(pn, 1, iters=30)
        if r: found = trial; break
    print('  T=1 routes after same-kind re-placement trial', found)

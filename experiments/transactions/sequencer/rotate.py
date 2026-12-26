"""Rotate the three simultaneous full-duplex UARTs across all eleven sites."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sys

from migrate import convert, read, put
from local import EDGE
from clusters import HUB, GROUPS
from itertools import permutations
import precommit_sim as sim

PAGE_IDS = (6,7,9,10,13,3,4,5,8,11,12)


def placement(n):
    # Every site takes its turn handling primary TX and primary RX.
    tx, rx = 3+n, 3+(n+1)%11
    for a,b,c,d in permutations(sorted(set(HUB)-{tx,rx}),4):
        if len({HUB[x] for x in (tx,a,b)}) != 3:
            continue
        if len({HUB[x] for x in (rx,c,d)}) != 3:
            continue
        mapping = {13:tx, 10:rx, 5:a, 6:b, 7:c, 9:d}
        spare = sorted(set(HUB)-set(mapping.values()))
        mapping.update(zip(sorted(set(HUB)-set(mapping)),spare))
        return mapping
    raise ValueError('no conflict-free placement')


def rotate(v, n):
    site = placement(n).__getitem__
    image = v
    for c in range(3,14):
        for start,width in ((160,80),(368,112)):
            value = v >> (512*c+start) & ((1<<width)-1)
            image = put(image,512*site(c)+start,width,value)
    for c in HUB:
        image = put(image,512*c+226,4,0)
    for c in (5,6,13,7,9,10):
        client = site(c)
        root = HUB[client]
        bit = 226 if c in (5,6,13) else 228
        image = put(image,512*root+bit,2,GROUPS[root][1].index(client))
    for off in (109,113,117,121):
        image = put(image,7680+off,4,HUB[site(5 if off == 121 else v >> (7680+off) & 15)])
    pages = sum(1 << PAGE_IDS.index(HUB[site(c)]) for c in (7,9))
    image = put(image,329*8,5,pages & 31)
    image = put(image,(64*5+19)*8,6,pages >> 5)
    for i in range(6):
        base = EDGE+80*(i//2)
        if v >> (base+40+6*(i%2)) & 1:
            for off in (base+52+12*(i%2),base+58+12*(i%2)):
                x = v >> off & 63
                if x >= 2:
                    c,bit = divmod(x-2,4)
                    image = put(image,off,6,4*site(c)+2+bit)
    return image


def run(dest, src):
    sim.TEST = dest/'test'
    logs = dest/'local_rotations'
    logs.mkdir(exist_ok=True)
    paths = list(src.glob('*.hex'))
    if len(paths) != 1 or read(paths[0]) >> (329*8) & 31 != 6 or read(paths[0]) >> 7801 & 15 != 7:
        raise ValueError('expected the page-backed triple UART burst')
    name = paths[0].name.split('.')[0]
    cpus = sorted(os.sched_getaffinity(0))

    def replay(n):
        target = logs/str(n)
        convert(src,target,n,encode=rotate)
        for suffix in ('mesh','load'):
            path = next(target.glob(f'*.{suffix}.json'))
            obj = json.loads(path.read_text())
            for st in obj.get('load',[]):
                if st['addr'] == 8216:
                    st['value'] = placement(n)[st['value']]
            for item in [*obj.get('streams',{}).values(),*obj.get('pe_held',[])]:
                if 'cell' in item:
                    item['cell'] = placement(n)[item['cell']]
                    if suffix == 'mesh':
                        item['cell'] = HUB[item['cell']]
            path.write_text(json.dumps(obj,indent=2))
        _,ok,_,log = sim.run((target,name),'verilator',logs,cpus[n%len(cpus)])
        print(n, 'PASS' if ok else log,flush=True)
        return ok

    with ThreadPoolExecutor(5) as pool:
        if not all(list(pool.map(replay,range(11)))):
            raise SystemExit(1)


if __name__ == '__main__':
    from tempfile import TemporaryDirectory
    from migrate import fixtures
    dest, original = map(Path,sys.argv[1:])
    # Force every physical placement, starting from the pre-optimization ABI.
    with TemporaryDirectory(dir=dest) as staging:
        raw = Path(staging)/original.name
        fixtures(original,raw)
        run(dest,raw)

"""Audit physical byte routes separately from host buffer reservations."""
import argparse
from collections import Counter
import json
from pathlib import Path

from architecture.grid12.compiler.lower import lower, NATIVE
from architecture.grid12.memory.allocate import pack, schedule


def routes(bindings):
    # Zero is disconnected. A packed writer2 has two independent producers.
    return [(name, (value & 15)-1) for name, value in
            zip(('reader','writer','reader2','writer2','page'), [*bindings,bindings[3]>>4])
            if value & 15]


def audit(path, profile=None):
    interface = path.with_suffix('.mesh.json')
    if path.name.endswith('.mesh_3x4_temporal.hex'):
        from architecture.grid12.fixtures import read
        image, meta = read(path)
    else:
        words = path.read_text().split()
        assert len(words) == 277
        value = sum(int(w,16) << (32*i) for i,w in enumerate(words))
        meta = (json.loads(interface.read_text()) if interface.exists() else
                dict(contract=NATIVE, logic_format='lut30-paired-v2', fabric={}))
        image, meta = lower(value, meta, profile)
    links = routes(image[852:856])
    rows = Counter(site//4 for _,site in links)
    directed = Counter((site//4, name.startswith('r')) for name,site in links)
    assert schedule(links,False)[0] == max(rows.values(),default=1)
    assert schedule(links,True)[0] == max(directed.values(),default=1)
    result = dict(links=len(links), shared=max(rows.values(),default=0),
                  duplex=max(directed.values(),default=0),
                  both=any(directed[r,True] and directed[r,False] for r in rows),
                  pages=any(n=='page' for n,_ in links))
    if interface.exists():
        regions = meta.get('dma_buffers',{})
        buffers = list(regions.values())
        for writers in (1,2):
            for chain in (False,True):
                plan = pack(links,regions,writers,chain)
                result[f'w{writers}_chain{int(chain)}'] = plan is not None
        if plan is not None:
            result['one_bank'] = len({p['engine']//3 for p in plan['parts']})<=1
            result['plan'] = plan
        result.update(large=any(b['bytes']>512 for b in buffers),
                      split=any(b['base']<1024<b['base']+b['bytes'] for b in buffers),
                      total=sum(b['bytes'] for b in buffers))
    return dict(result, routes=links)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--check-profiles',action='store_true')
    args = p.parse_args()
    data = {str(f):audit(f) for f in sorted(args.root.rglob('*.hex'))}
    if not data:
        raise ValueError('empty corpus')
    if args.check_profiles:
        profiles = json.loads(Path(__file__).with_name('profiles.json').read_text())
        expected = {tuple(map(tuple,v['routes'])):v['images'] for v in profiles.values()}
        observed = Counter(tuple(v['routes']) for v in data.values())
        if observed != expected:
            raise ValueError('binding histogram changed, review the new mappings')
    args.out.write_text(json.dumps(data,indent=2)+'\n')
    print(len(data))
    for key in next(iter(data.values())):
        if key not in ('routes','plan'):
            print(key,Counter(d.get(key) for d in data.values()))

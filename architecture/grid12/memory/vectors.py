"""Expand real reservations or stress a bare binding with synthetic lengths."""
from pathlib import Path
import json
import sys
from architecture.grid12.memory.allocate import pack


def encode(links, sizes, dual):
    plan = pack(links,sizes,dual=dual)
    assert plan is not None
    start = base = length = site = slot = chain = 0
    for p in plan['parts']:
        i = p['engine']
        start |= int(not p['chained'])<<i
        base |= p['base']<<(10*i)
        length |= p['length']<<(11*i)
        site |= p['site']<<(4*i)
        slot |= p['slot']<<(2*i)
        if p['chained']:
            chain |= 1 if i==3 else 2
    return ' '.join(f'{v:x}' for v in (plan['period']-1,chain,start,base,length,site,slot))


if __name__ == '__main__':
    dual = int(sys.argv[1])
    for filename in sys.argv[2:]:
        for case in json.loads(Path(filename).read_text()).values():
            if 'total' in case and 'plan' not in case:
                raise ValueError('unallocated fixture')
            if 'plan' in case:
                sizes = {}
                for part in case['plan']['parts']:
                    key = 'writer2' if part['stream']=='page' else part['stream']
                    sizes.setdefault(key,dict(bytes=0))['bytes'] += part['length']
            else:
                sizes = {n:dict(bytes=17) for n,_ in case['routes']}
            print(encode(case['routes'],sizes,dual))
    for p in range(12):
        # Reach all PE taps from each bank, including the non-serial sites.
        # Also run an east-only descriptor while the host owns the west.
        print(f'0 0 8 0 {17 << 33:x} {p << 12:x} 0')
        q = (p+1)%12
        print(encode([('reader',p),('reader2',q),('writer',p),('writer2',q)],
                     {n:dict(bytes=512) for n in ('reader','reader2','writer','writer2')},dual))

"""Allocate disjoint contiguous regions with one reader and writer per bank."""
from itertools import permutations


def allocate(buffers, direct=()):
    """Minimize crossing bytes. A pair of same-direction engines cannot share a bank."""
    sizes = {name: buf['bytes'] for name,buf in buffers.items()}
    if set(sizes) - {'reader','writer','reader2','writer2'}:
        raise ValueError('unknown DMA endpoint')
    if any(n not in range(1,2048) for n in sizes.values()) or sum(sizes.values())>2048:
        raise ValueError('invalid DMA reservations')
    if set(direct) - sizes.keys():
        raise ValueError('missing direct DMA buffer')
    best = None
    for order in permutations(sizes):
        # Between packed intervals, the only useful gap moves a suffix up
        # to the bank boundary or the end of SRAM.
        for split in range(len(order)+1):
            for gap in (0,2048-sum(sizes.values()),1024-sum(sizes[k] for k in order[:split])):
                if gap < 0 or sum(sizes.values())+gap > 2048:
                    continue
                rows = {}
                cost = cursor = 0
                for i,name in enumerate(order):
                    cursor += gap if i==split else 0
                    n = sizes[name]
                    low = max(0,min(n,1024-cursor))
                    cost += low if name.endswith('2') else n-low
                    rows[name] = dict(base=cursor,bytes=n)
                    cursor += n
                if any(rows[k]['base'] < 1024*int(k.endswith('2')) or
                       rows[k]['base']+sizes[k] > 1024*(1+int(k.endswith('2'))) for k in direct):
                    continue
                if any(name+'2' in rows and name in rows and
                       (rows[name]['base']+sizes[name]>1024 or rows[name+'2']['base']<1024)
                       for name in ('reader','writer')):
                    continue
                score = cost, sum(abs(row['base']-buffers[name]['base']) for name,row in rows.items())
                if best is None or score<best[0]:
                    best = score,rows
    if best is None:
        raise ValueError('simultaneous DMA engines conflict')
    return best[1]

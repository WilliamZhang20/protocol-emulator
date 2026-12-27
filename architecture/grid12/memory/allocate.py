"""Pack live buffers and color independent byte routes before execution."""
from collections import Counter
from itertools import permutations


def schedule(links, dual):
    slots = {}
    load = Counter()
    ports = set()
    for name, site in links:
        if not 0 <= site < 12 or name in slots:
            raise ValueError('invalid route')
        port = (site, name.startswith('reader'))
        if port in ports:
            raise ValueError('duplicate PE byte port')
        ports.add(port)
        lane = (site//4, dual and port[1])
        slots[name] = load[lane]
        load[lane] += 1
    period = max(load.values(),default=1)
    if period>4:
        raise ValueError('slot budget exceeded')
    return period, slots


def pack(links, buffers, writers=2, chain=True, dual=True):
    """Search contiguous left-packed regions with an optional bank break.

    One stream may span both banks, with its continuation on the same
    descriptor index. Reuse the slot across the two mutually exclusive parts.
    """
    period, slots = schedule(links,dual)
    sizes = {k:v['bytes'] for k,v in buffers.items()}
    sites = dict(links)
    if 'page' in sites:
        if sizes.get('writer2') != 512:
            raise ValueError('packed writer requires two 256-byte pages')
        sizes['writer2'] = sizes['page'] = 256
    if sites.keys()!=sizes.keys() or any(n<=0 for n in sizes.values()):
        raise ValueError((sites,sizes))
    d = writers+1
    best = None
    for order in permutations(sizes):
        for gap in range(len(order)+1):
            used = set()
            pos = 0
            parts = []
            for i,name in enumerate(order):
                if i==gap and pos<1024:
                    pos = 1024
                end = pos+sizes[name]
                read = name.startswith('reader')
                split = pos<1024<end
                if end>2048 or (split and not chain):
                    break
                banks = range(pos//1024,(end-1)//1024+1)
                # Reserve the last writer in both banks for a split.
                choices = [0] if read else [writers] if split else range(1,d)
                index = next((k for k in choices if all(b*d+k not in used for b in banks)),None)
                if index is None:
                    break
                for b in banks:
                    start = max(pos,1024*b)
                    size = min(end,1024*(b+1))-start
                    used.add(b*d+index)
                    parts.append(dict(engine=b*d+index,base=start-1024*b,length=size,
                                      stream=name,site=sites[name],slot=slots[name],
                                      chained=split and b==1))
                pos = end
            else:
                score = (len(parts),len({p['engine']//d for p in parts}),pos)
                if best is None or score<best[0]:
                    best = score, dict(period=period,parts=parts)
    return best and best[1]

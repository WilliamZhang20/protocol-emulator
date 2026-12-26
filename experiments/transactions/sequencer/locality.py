"""Place serial streams near their DMA ports, legalizing each move against fabric routing."""
from itertools import permutations
import json
from pathlib import Path
import sys
from subprocess import TimeoutExpired

from migrate import read, put, convert
from clusters import GROUPS, HUB
from capabilities import supports, validate, SERIAL, TIMERS
from bindings import rebind_functions
from local import EDGE
from routing import decode_tracks, endpoint, injections, OFFSETS, POSITION, audit
from exact import solve, NoRoute, alternatives

ROOTS = tuple(GROUPS)
FIELDS = (109, 113, 117, 121)
PAGE = 329 * 8


def assignments(v):
    """Yield (physical Q, RX/TX selector bit, home domain, vector field)."""
    for field in FIELDS:
        if field >= 117 and not v >> 7805 & 1:
            continue
        h = v >> (7680 + field) & 15
        if h == 15:
            continue
        bit = 226 if field in (113, 121) else 228
        yield GROUPS[h][1][v >> (512*h + bit) & 3], bit, int(field >= 117), field
    if v >> PAGE & 31:
        for i,h in enumerate(ROOTS):
            if v >> (PAGE+i) & 1 and h != v >> 7797 & 15:
                yield GROUPS[h][1][v >> (512*h+228) & 3], 228, 1, None


def cost(uses, mapping):
    return sum((HUB[mapping[c]] >= 9) != side for c,_,side,_ in uses)


def track_requests(v):
    # Resolve a compact image back to symbolic producers. Constants and
    # row events move with their sink configuration and consume no tracks.
    offsets = [512*c+192+5*i for c in range(15)
               for i in range(6 if c in HUB else 8)]
    offsets.extend(512*c+bit for c in HUB for bit in (232,236))
    offsets.extend(512*3+64+5*i for i in range(5))
    offsets.extend(512*4+32+5*i for i in range(4))
    offsets.append(512*6+64)
    used = [o for o in offsets if 2 <= (v >> o & (15 if endpoint(o)[1]=='return' else 31)) < 20]
    return dict(decode_tracks(v, used, injections(v)))


def reroute(image, mapping, requests):
    moved = {}
    for off,src in requests.items():
        c,bit = divmod(off,512)
        if c in HUB and 192 <= bit < 240:
            off = 512*mapping[c]+bit
        if isinstance(src,int):
            if src < 2:
                raise NoRoute('undriven input')
            cell,line = divmod(src-2,4)
            src = 4*mapping.get(cell,cell)+2+line
        elif src[0]=='inject':
            src = ('inject',mapping.get(src[1],src[1]),src[2])
        moved[off] = src
    return solve(image,moved,timeout=1)


def choose(v, streams, *, compact=False):
    if compact:
        validate(v)
    identity = {c:c for c in HUB}
    # The dynamic compare selector aliases the secondary endpoint field.
    if v >> 7807 & 1 or v >> 2640 & 0x00800080:
        return v,identity
    sites = [c for c in HUB if not v >> (512*c+224) & 1]
    if len(sites) > 6:
        return v,identity
    uses = list(assignments(v))
    if not uses or any(c not in sites for c,_,_,_ in uses):
        return v,identity
    held = [s['cell'] for s in streams.values() if s['port']=='held']
    if any(s['port']=='host' for s in streams.values()) or any(c not in sites for c in held):
        return v,identity
    clients = [(c,b) for c,b,_,_ in uses] + [(c,226) for c in held]
    baseline = cost(uses,identity)
    if not baseline:
        return v,identity
    candidates = []
    for order in permutations(sites):
        m = {**identity,**dict(zip(sites,order))}
        if compact and any(not supports(v,c,m[c]) for c in sites):
            continue
        if len({(HUB[m[c]],b) for c,b in clients}) != len(clients):
            continue
        # Held writes address an adapter directly.
        if any(m[c] != HUB[m[c]] for c in held):
            continue
        key = (cost(uses,m),sum(c!=m[c] for c in sites))
        if key[0] < baseline:
            candidates.append((key,m))
    requests = track_requests(v)
    for _,m in sorted(candidates,key=lambda item:item[0])[:8]:
        try:
            if requests:
                return reroute(remap(v,m),m,requests),m
            return remap(v,m),m
        except (NoRoute,TimeoutExpired):
            continue
    return v,identity


def remap(v, m):
    if all(c==x for c,x in m.items()):
        return v
    image = v
    for c,d in m.items():
        for start,width in ((160,80),(368,112)):
            value = v >> (512*c+start) & ((1<<width)-1)
            image = put(image,512*d+start,width,value)
    for h in HUB:
        image = put(image,512*h+226,4,0)
    mask = 0
    for c,bit,_,field in assignments(v):
        h = HUB[m[c]]
        image = put(image,512*h+bit,2,GROUPS[h][1].index(m[c]))
        if field is not None:
            image = put(image,7680+field,4,h)
        if field in (117,None) and v >> PAGE & 31:
            mask |= 1 << ROOTS.index(h)
    image = put(image,PAGE,5,mask)
    for i in range(6):
        base = EDGE+80*(i//2)
        if v >> (base+40+6*(i%2)) & 1:
            for off in (base+52+12*(i%2),base+58+12*(i%2)):
                x = v >> off & 63
                if x >= 2:
                    c,bit = divmod(x-2,4)
                    image = put(image,off,6,4*m.get(c,c)+2+bit)
    if list(assignments(image)) != [(m[c],b,s,f) for c,b,s,f in assignments(v)]:
        raise ValueError('stream owner mismatch after placement')
    return image


def shorten_crc(v):
    """Avoid detours on the combinational path through a CRC and back to a Q."""
    requests = track_requests(v)
    blocked = injections(v)
    image = v
    for off, src in requests.items():
        cell,bit = divmod(off,512)
        if not ((cell==3 and 64<=bit<89) or (cell==4 and 32<=bit<52)):
            continue
        if not isinstance(src,int) or src < 2:
            continue
        target,kind = endpoint(off)
        start = POSITION[(src-2)//4]
        minimum = abs(start//5-target//5) + abs(start%5-target%5)
        # Reuse an already minimal route if one exists. Otherwise only
        # occupy idle tracks. Preserve paths feeding other sinks.
        options = []
        for sel,path in alternatives(src,target,kind):
            if len(path)!=minimum:
                continue
            edits = []
            for p,k,code in path:
                slot = OFFSETS[p,k]
                old = image >> slot & 15
                if (p,k) in blocked or old not in (0,code):
                    break
                if not old:
                    edits.append((slot,code))
            else:
                options.append((len(edits),sel != (image>>off & 31),sel,edits))
        if options:
            _,_,sel,edits = min(options)
            for slot,code in edits:
                image = put(image,slot,4,code)
            image = put(image,off,5,sel)
    if image != v:
        audit(image,requests,blocked)
    return image


def optimize(src, dest, *, compact=False):
    plans = {}
    before = after = changed = total = 0
    for path in sorted(src.glob('*.hex')):
        v = read(path)
        streams = json.loads(path.with_suffix('.mesh.json').read_text())['streams']
        image,m = choose(v,streams,compact=compact)
        image = shorten_crc(image)
        if compact:
            validate(image)
        if v in plans and plans[v] != (image,m):
            raise ValueError('identical vectors have conflicting endpoint metadata')
        plans[v] = image,m
        uses = list(assignments(v))
        total += len(uses)
        before += cost(uses,{c:c for c in HUB})
        after += cost(uses,m)
        changed += image != v
    convert(src,dest,'domains',encode=lambda v,_:plans[v][0])
    for path in src.glob('*.hex'):
        v = read(path)
        image,m = plans[v]
        if compact:
            path_meta = dest/path.with_suffix('.mesh.json').name
            meta = json.loads(path_meta.read_text())
            meta['sequencer'] = dict(target='grid15-compact-v1', timers=TIMERS,
                                     source_params=meta.pop('params', {}),
                                     serial=SERIAL, serial_placement={c:m[c] for c in SERIAL
                                     if not v >> (512*c+224) & 1},
                                     timer_placement=meta.pop('timer_placement', {}))
            path_meta.write_text(json.dumps(meta,indent=2))
        if v == image:
            continue
        for suffix in ('mesh','load'):
            target = dest/path.with_suffix(f'.{suffix}.json').name
            obj = json.loads(target.read_text())
            rebind_functions(obj,m)
            for op in obj.get('load',[]):
                if op['addr']==8216:
                    op['value'] = m.get(op['value'],op['value'])
            for item in [*obj.get('streams',{}).values(),*obj.get('pe_held',[])]:
                if 'cell' in item:
                    c = item['cell']
                    item['cell'] = HUB[m[c]] if suffix=='mesh' else m.get(c,c)
            target.write_text(json.dumps(obj,indent=2))
    print(f'{src.name}: {changed} remapped, remote endpoints {before} -> {after} of {total}')


if __name__ == '__main__':
    optimize(*map(Path,sys.argv[1:]))

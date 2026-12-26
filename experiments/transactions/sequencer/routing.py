"""Rebuild GRID15 tracks from symbolic PE, CRC and stream sources."""
from collections import deque
from functools import lru_cache
from random import Random

from uniform import LAYOUT
from check_local import decode
from local import OFFSETS, PORTS, STEP, active, put, injection_mask
from architecture.fabric import OWNER

POSITION = tuple(LAYOUT.index(i) for i in range(15))
FORWARD = [tuple(range(3)) if k < 3 else tuple(range(3,6)) if k < 6 else
           tuple(range(10)) if k < 10 else (*range(6), *range(10,14)) for k in range(14)]
TRACKS = sum(15 << off for off in OFFSETS.values())


def forward(p, k):
    # Eastbound turns at SB6 replace the diagonal tap into CRC7.
    if p == 6 and k < 3:
        return (0, 1, 2, 6, 7, 8, 9)
    return FORWARD[k]


def endpoint(off):
    cell, bit = divmod(off, 512)
    if (bit in (32,36) and cell != 4) or (bit in (232,236) and 3 <= cell <= 13):
        return POSITION[cell], 'return'
    if cell == 3 and bit < 192:
        return 7, 'crc'
    return POSITION[cell], 'normal'


def injections(v):
    # All original CRC and serial insertion sites retain their switches.
    result = {}
    for p, c in enumerate(OWNER):
        bits = v >> (512*c) & injection_mask(p)
        for k in active(p):
            code = bits >> (2*k) & 3
            if code:
                result[p,k] = ('inject',c,code)
    return result


def path(src, target, kind, occupied):
    queue = deque()
    if isinstance(src, int):
        queue.append((POSITION[(src-2)//4], None, []))
    elif src[0] == 'stream':
        for row in range(3):
            queue.append((5*row,src[1],[]))
    for (p,k), signal in occupied.items():
        if signal == src:
            queue.appendleft((p+STEP[PORTS[k]], k, []))
    seen = set()
    while queue:
        p, slot, steps = queue.popleft()
        if (p,slot) in seen:
            continue
        seen.add((p,slot))
        if p == target:
            if slot is not None:
                return slot+(2 if kind == 'return' else 6), steps
            if kind != 'return':
                return (src-2)%4+2, steps
        for k in active(p):
            if (p,k) in occupied:
                continue
            if slot is None:
                code = 1+(src-2)%4
            elif slot in forward(p,k):
                code = 5+forward(p,k).index(slot)
            else:
                continue
            queue.append((p+STEP[PORTS[k]], k, steps+[(p,k,code)]))
    raise ValueError((src,target,kind))


def decode_tracks(v, offsets, injected):
    @lru_cache(None)
    def arrival(p,k):
        if p%5 == 0 and k < 3:
            return ('stream',k)
        prev = p-STEP[PORTS[k]]
        if (prev,k) in injected:
            return injected[prev,k]
        if (prev,k) not in OFFSETS:
            return 0
        code = v >> OFFSETS[prev,k] & 15
        if code == 0:
            return 0
        if code <= 4:
            return 4*LAYOUT[prev]+1+code
        return arrival(prev, forward(prev,k)[code-5])

    for off in offsets:
        p, kind = endpoint(off)
        sel = v >> off & (15 if kind == 'return' else 31)
        if kind == 'return':
            value = arrival(p,sel-2)
        elif sel >= 6:
            value = arrival(p,sel-6)
        else:
            value = 4*LAYOUT[p]+sel
        yield off, value


def audit(v, expected, injected):
    for off, value in decode_tracks(v, expected, injected):
        if value != expected[off]:
            raise ValueError((off,expected[off],value))


def requests_for(v):
    decoded = decode(v, False)
    decoded.pop('pads')
    requests = {}
    for off, src in decoded.items():
        if src == 0:
            mask = 15 if endpoint(off)[1] == 'return' else 31
            if v >> off & mask:
                raise ValueError('nonconstant selector reads an undriven track')
        elif src != 1 and not (isinstance(src, tuple) and src[0] == 'event'):
            requests[off] = src
    return requests


def route(v):
    if v >> (330*8) & 0x00800080:
        raise ValueError('split driver needs explicit routing')
    # The extra L14 input of a lowered unit counter is a direct event.
    if v >> (14*512+207) & 31 in range(2,20):
        raise ValueError('unexpected fourth input at L14')
    requests = requests_for(v)
    injected = injections(v)
    order = list(requests)
    rng = Random(0)
    for _ in range(32):
        image = v & ~TRACKS
        occupied = injected.copy()
        try:
            for off in order:
                src = requests[off]
                pos, kind = endpoint(off)
                sel, steps = path(src,pos,kind,occupied)
                for p,k,code in steps:
                    occupied[p,k] = src
                    image = put(image,OFFSETS[p,k],4,code)
                image = put(image,off,4 if kind=='return' else 5,sel)
        except ValueError:
            rng.shuffle(order)
            continue
        audit(image,requests,injected)
        return image
    from exact import solve
    return solve(v, requests)


def place(v, mapping=None):
    """Try timer-site exchanges when fixed placement is congested."""
    from itertools import combinations
    from relocate import TIMER_MASK
    from local import EDGE
    from exact import NoRoute, solve
    try:
        return route(v)
    except NoRoute:
        pass
    decoded = requests_for(v)
    for a,b in combinations((3,4,5,8,11,12),2):
        def swap(c):
            return b if c == a else a if c == b else c

        def source(x):
            if not isinstance(x,int) or x < 2:
                return x
            c,bit = divmod(x-2,4)
            return 4*swap(c)+2+bit

        req = {}
        for off,x in decoded.items():
            c,bit = divmod(off,512)
            if 192 <= bit < 207:
                off = 512*swap(c)+bit
            req[off] = source(x)
        diff = ((v >> (512*a)) ^ (v >> (512*b))) & TIMER_MASK
        image = v ^ (diff << (512*a)) ^ (diff << (512*b))
        for i in range(6):
            base = EDGE+80*(i//2)
            if v >> (base+40+6*(i%2)) & 1:
                for off in (base+52+12*(i%2),base+58+12*(i%2)):
                    image = put(image,off,6,source(v >> off & 63))
        try:
            result = solve(image,req)
            if mapping is not None:
                for original, site in mapping.items():
                    mapping[original] = swap(site)
            return result
        except NoRoute:
            continue
    raise ValueError('no legal timer exchange')

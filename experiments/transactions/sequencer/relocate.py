"""Move T14 into an idle timer using free or matching GRID15 tracks."""
from collections import deque
from local import POSITION, OWNER, PORTS, STEP, OFFSETS, injection_mask, active, put, EDGE
from check_local import decode
from pe_usage import SITES

TIMER_MASK = (0x7fff << 192) | (0xffffffffffffffff << 368)


def connect(v, source, target, bit):
    queue = deque([(POSITION[source], None, v)])
    seen = set()
    while queue:
        p, slot, image = queue.popleft()
        if (p, slot) in seen:
            continue
        seen.add((p, slot))
        if p == POSITION[target]:
            return image, 6+slot if slot is not None else 2+bit
        for k in active(p):
            if image >> (512*OWNER[p]) & injection_mask(p) & (3 << (2*k)):
                continue
            forward = (range(3) if k < 3 else range(3,6) if k < 6 else
                       range(10) if k < 10 else (*range(6), *range(10,14)))
            if slot is not None and slot not in forward:
                continue
            code = 1+bit if slot is None else 5+forward.index(slot)
            if image >> OFFSETS[p,k] & 15 not in (0, code):
                continue
            queue.append((p+STEP[PORTS[k]], k, put(image, OFFSETS[p,k], 4, code)))
    raise ValueError(f'no vacant path {source} to {target}')


def move(v, dest):
    old, new = 512*14, 512*dest
    if v >> new & TIMER_MASK or (dest == 5 and v >> (328*8) & 1):
        raise ValueError('busy')
    d = decode(v, False)
    expected = d.copy()
    image = v & ~(TIMER_MASK << old)
    image |= (v >> old & TIMER_MASK) << new
    for offset, value in d.items():
        if offset == 'pads':
            continue
        target = offset // 512
        moved = old+192 <= offset < old+207
        if moved:
            expected[offset] = 0
            offset += new-old
            target = dest
            expected[offset] = value
        if not isinstance(value, int) or value < 2:
            continue
        source, bit = divmod(value-2, 4)
        if source == 14:
            source = dest
            expected[offset] = 4*dest+2+bit
        elif not moved:
            continue
        image, sel = connect(image, source, target, bit)
        image = put(image, offset, 5, sel)
    def replace(x):
        return x-4*(14-dest) if 58 <= x < 62 else x
    expected['pads'] = sorted(((ctrl, tuple(map(replace, pair))) for ctrl,pair in d['pads']), key=repr)
    for i in range(6):
        base = EDGE+80*(i//2)
        if v >> (base+40+6*(i%2)) & 1:
            for off in (base+52+12*(i%2),base+58+12*(i%2)):
                image = put(image, off, 6, replace(v >> off & 63))
    if decode(image, False) != expected:
        raise ValueError('affected unrelated tap')
    return image


def relocate(v, mapping=None):
    if not (v >> (512*14) & TIMER_MASK):
        return v
    if v >> (330*8) & 0x00800080:
        raise ValueError('split pads')
    logic = unit_counter(v)
    if logic is not None:
        if mapping is not None:
            mapping[14] = None
        return logic
    for dest in SITES['timer'][:-1]:
        try:
            image = move(v, dest)
            if mapping is not None:
                mapping[14] = dest
            return image
        except ValueError:
            continue
    raise ValueError('no legal T14 relocation')


def unit_counter(v):
    # Only static count-to-one operations. LUT0 holds level, LUT1 emits tick.
    # A/B/C select in[k+1], in[k+2], q0 with C selector 2.
    base = 512*14
    cfg = v >> (base+368) & 0xffffffffffffffff
    start, stop, aux = (v >> (base+192+5*i) & 31 for i in range(3))
    if cfg == 0x500010001 and aux == 0:
        inputs = [start, stop, stop, start]
        level = (1 << 26) | 0xaaaa  # sample stop only on start
        tick = (2 << 20) | 0x0808  # stop & start & !q0
    elif cfg == 0x400010001:
        inputs = [0, start, aux, start]
        level = (2 << 20) | 0x3232  # (start | q0) & !aux
        tick = (2 << 20) | 0x0404   # !aux & start & !q0
    else:
        return None
    image = v & ~(TIMER_MASK << base)
    image |= sum(x << (base+192+5*i) for i,x in enumerate(inputs))
    return image | ((level | tick << 30) << (base+368))

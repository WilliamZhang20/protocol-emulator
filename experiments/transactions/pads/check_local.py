"""Compare symbolic sink identities before and after local I/O routing."""
from argparse import ArgumentParser
from functools import lru_cache
from pathlib import Path

from architecture.fabric import KINDS, OWNER, injection_mask
from local import EDGE, EXTRA, NW, OFFSETS, PORTS, SIDES, STEP, event_offset, ports, route, sinks
from study import fields, read


def decode(v, local, northwest=False):
    boundary = ports() if local and not northwest else {}

    def event(i):
        return ('event', (v >> event_offset(i)) & 1023)

    @lru_cache(None)
    def arrival(p, k):
        if (p, k) in boundary:
            return event(boundary[p, k])
        if p % 5 == 0 and k < 3:
            return ('stream', k)
        prev = p - STEP[PORTS[k]]
        if (prev, k) not in OFFSETS:
            return 0
        owner = OWNER[prev]
        inj = (v >> (512*owner) & injection_mask(prev)) >> (2*k) & 3
        if inj:
            return ('inject', owner, inj)
        code = v >> OFFSETS[prev,k] & 15
        if not code or code == 15:
            return 0
        if code <= 4:
            return 4*owner + code + 1
        if northwest and prev % 5 < 2 and k < 3 and 8 <= code <= 11:
            return event(4*(prev//5)+code-8)
        forward = (range(3) if k < 3 else range(3,6) if k < 6 else
                   range(10) if k < 10 else (*range(6), *range(10,14)))
        return arrival(prev, forward[code-5])

    def source(p, sel):
        if sel < 2:
            return sel
        if sel < 6:
            return 4*OWNER[p]+sel
        if sel < 20:
            return arrival(p, sel-6)
        if northwest and p % 5 < 2 and sel < 24:
            return event(4*(p//5)+sel-20)
        return 0 if local else event(sel-20)

    result = {}
    for p, c in enumerate(OWNER):
        for off in sinks(p):
            sel = v >> off & 31
            if p == 7 and 512*c+64 <= off < 512*c+89 and 2 <= sel < 6:
                result[off] = arrival(6, sel+4)
            else:
                result[off] = source(p, sel)
        if KINDS[c] == 'shifter':
            for off in (512*c+32, 512*c+36):
                sel = v >> off & 15
                result[off] = arrival(p, sel-2) if sel >= 2 else sel
    pads = []
    for i, pair in enumerate(fields(v)):
        ctrl = v >> (EDGE+80*(i//2)+40+6*(i%2)) & 63
        if ctrl & 1:
            pads.append((ctrl, tuple(source((NW if northwest else SIDES)[i], s) for s in pair) if local else pair))
    result['pads'] = sorted(pads, key=repr)
    return result


def check(v, new, northwest=False):
    if new is None:
        raise ValueError('unroutable')
    old, after = decode(v, False), decode(new, True, northwest)
    if old != after:
        raise ValueError([(k, old[k], after[k]) for k in old if old[k] != after[k]])


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('images', type=Path, nargs='+')
    for directory in parser.parse_args().images:
        paths = list(directory.glob('*.hex'))
        if not paths:
            parser.error(f'no images in {directory}')
        for path in paths:
            v = read(path)
            try:
                check(v, route(v, SIDES, EXTRA)[1])
            except ValueError as error:
                raise ValueError(path.name) from error
        print(directory.name, len(paths), 'matched')

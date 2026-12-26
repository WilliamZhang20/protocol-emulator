"""Fixed-PE I/O routing experiment for GRID15. No changes to the physical pin mux."""
from argparse import ArgumentParser
from collections import Counter, deque
from pathlib import Path

from architecture.fabric import OWNER, POSITION, KINDS, BASE, STEP, active, injection_mask
from study import fields, read

EXTRA = ((0, 10), (10, 6), (10, 7), (1, 10))
EXTRA_IDS = (3, 7, 11, 2)
NW = (0, 1, 5, 10, 3, 4)
EAST = (4, 4, 9, 9, 14, 14)
SIDES = (0, 4, 5, 9, 10, 14)
PORTS = (0, 0, 0, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3)
OFFSETS = {(p, k): 8*BASE[p] + 4*i for p in range(15) for i, k in enumerate(active(p))}
EDGE = 996*8


def sinks(site):
    c = OWNER[site]
    count = {'timer': 3, 'logic': 8, 'shifter': 6}[KINDS[c]]
    for i in range(count):
        yield c*512 + 192 + 5*i
    if c == 6:
        yield c*512 + 64
    if site in (3, 7):
        for i in range(4 if site == 3 else 5):
            yield c*512 + (32 if site == 3 else 64) + 5*i


def event_offset(i):
    return EDGE + 80*(i//4) + 10*(i%4)


def put(v, pos, width, value):
    if not 0 <= value < 1 << width:
        raise ValueError(value)
    return (v & ~(((1 << width)-1) << pos)) | (value << pos)


def route(v, anchors=EAST, mode='switch', reverse=False):
    # Track keys identify the receiving switch and incoming slot.
    blocked = set()
    requests = {}
    for p, c in enumerate(OWNER):
        for off in sinks(p):
            sel = v >> off & 31
            if sel >= 20:
                event = v >> event_offset(sel-20) & 1023
                requests.setdefault((p, event), []).append(off)
            elif sel >= 6:
                blocked.add((p, sel-6))
            elif p == 7 and 512*c+64 <= off < 512*c+89 and sel >= 2:
                blocked.add((6, sel+4))  # CRC north tap from site 11
        if KINDS[c] == 'shifter':
            for shift in (32, 36):
                sel = v >> (512*c+shift) & 15
                if sel >= 2:
                    blocked.add((p, sel-2))
    occupied = {}
    for (p, k), off in OFFSETS.items():
        sel = v >> off & 15
        key = (p+STEP[PORTS[k]], k)
        if (injection_mask(p) & (3 << (2*k))) and (v >> (512*OWNER[p]+2*k) & 3):
            blocked.add(key)
        elif 1 <= sel <= 4:
            occupied[key] = 1 + 4*OWNER[p] + sel
        elif sel:
            blocked.add(key)
            if sel >= 5:
                blocked.add((p, sel-5 + (3 if 3 <= k < 6 else 4 if k >= 10 and sel >= 11 else 0)))
    # A new boundary driver replaces a formerly tied-low input. Any
    # existing reader of this slot must be checked by the symbolic audit.
    image = v

    def connect(signal, target):
        nonlocal image
        queue = deque()
        if signal < 64:
            p = POSITION[(signal-2)//4]
            if p == target:
                return 2 + (signal-2)%4
            queue.append((p, None, []))
        elif mode == 'nw':
            for row in sorted(range(3), key=lambda r: abs(r-target//5)):
                for lane in range(14,18):
                    key = (5*row, lane)
                    if key not in occupied:
                        queue.append((*key, [(key, event_offset(4*row+lane-14), signal-64)]))
        else:
            starts = sorted(range(3), key=lambda r: abs(r-target//5))
            for row in starts:
                for lane in range(3, 6):
                    key = (5*row+4, lane)
                    if isinstance(mode, tuple) and 4*row+lane-3 in EXTRA_IDS[:len(mode)]:
                        continue
                    if key not in blocked and key not in occupied:
                        queue.append((*key, [(key, event_offset(4*row+lane-3), signal-64)]))
            if isinstance(mode, tuple):
                for i, (site, lane) in enumerate(mode):
                    key = (site, lane)
                    if key not in blocked and key not in occupied:
                        queue.append((*key, [(key, event_offset(EXTRA_IDS[i]), signal-64)]))
        for key, value in occupied.items():
            if value == signal:
                queue.appendleft((*key, []))
        seen = set()
        while queue:
            p, slot, path = queue.popleft()
            if (p, slot) in seen:
                continue
            seen.add((p, slot))
            if p == target:
                for key, off, code in path:
                    occupied[key] = signal
                    image = put(image, off, 10 if off < 8*1026 else 4, code)
                return 6 + slot
            if slot is not None and slot >= 14 and p%5 < 1 and target%5 > p%5:
                queue.append((p+1, slot, path))
            for k in active(p):
                d = PORTS[k]
                q = p + STEP[d]
                if abs(q%5-target%5)+abs(q//5-target//5) >= abs(p%5-target%5)+abs(p//5-target//5):
                    continue
                if slot is not None and slot >= 14:
                    if d != 0:
                        continue
                elif slot is not None and PORTS[slot] != d and (d < 2 or slot >= 6):
                    continue
                if d >= 2 and p%5 != target%5:
                    continue
                key = (q, k)
                if key in occupied or key in blocked:
                    continue
                if slot is None:
                    code = 1 + (signal-2) % 4
                elif slot >= 14:
                    code = 8 + slot-14
                else:
                    skip = 3 if d == 1 else 4 if d == 3 and slot >= 10 else 0
                    code = 5 + slot - skip
                queue.append((q, k, path+[(key, OFFSETS[p,k], code)]))
        return None

    rows = [[], [], []]
    if mode != 'global':
        order = sorted(requests, reverse=reverse)
        for p, event in order:
            if mode == 'row':
                row = rows[p//5]
                if event not in row:
                    row.append(event)
                if len(row) > 4:
                    return 'input', None
                sel = 20+row.index(event)
                image = put(image, event_offset(4*(p//5)+sel-20), 10, event)
            else:
                sel = connect(64+event, p)
                if sel is None:
                    return 'input', None
            for off in requests[p,event]:
                image = put(image, off, 5, sel)
    if not anchors:
        return 'pass', image

    drivers = []
    for i, pair in enumerate(fields(v)):
        pos = EDGE + 80*(i//2) + 40 + 6*(i%2)
        control = v >> pos & 63
        if control & 1:
            drivers.append((control, pair))
        image = put(image, pos, 6, 0)
    drivers.sort(key=lambda item: sum(s > 1 for s in item[1]), reverse=True)

    def assign(i, free):
        nonlocal image
        if i == len(drivers):
            return True
        control, pair = drivers[i]
        tried = set()
        def distance(j):
            # A route spends a mux delay at every hop. Prefer direct taps,
            # breaking ties toward the pin cluster in NW order.
            target = anchors[j]
            sites = [POSITION[(s-2)//4] for s in pair if s >= 2]
            hops = [abs(p%5-target%5)+abs(p//5-target//5) for p in sites]
            return max(hops, default=0), sum(hops)

        for j in (sorted(free, key=distance) if mode == 'nw' else free):
            target = anchors[j]
            if target in tried:
                continue
            tried.add(target)
            old, saved = image, occupied.copy()
            codes = [s if s < 2 else connect(s, target) for s in pair]
            if None not in codes:
                base = EDGE + 80*(j//2)
                image = put(image, base+40+6*(j%2), 6, control)
                image = put(image, base+52+12*(j%2), 12, codes[0]+64*codes[1])
                if assign(i+1, [x for x in free if x != j]):
                    return True
            image = old
            occupied.clear()
            occupied.update(saved)
        return False

    return ('pass', image) if assign(0, list(range(6))) else ('output', None)


def ports():
    taps = dict(zip(EXTRA, EXTRA_IDS))
    for row in range(3):
        for k in range(3):
            event = 4*row+k
            if event not in EXTRA_IDS:
                taps[5*row+4, 3+k] = event
    return taps


def rtl(src, northwest=False):
    start = src.index('  wire [11:0] row_events')
    end = src.index('  // Bundles E/W/N/S.', start)
    src = src[:start] + src[end:]
    if northwest:
        # Preserve the west stream inputs. Codes 8..11 now select a
        # conditioned event on the first two eastbound channel bundles.
        src = src.replace("30'd0,row_events[R]", "38'd0,west_events")
        src = src.replace(
            '// Horizontal bundles have only seven nonzero choices. Leave the\n'
            '    // fourth bit of each nibble unstored, keeping byte addresses stable.',
            '// The first two eastbound bundles add four row events at codes 8..11.')

        src = src.replace("    wire [2:0] east, west;", '''    wire [3:0] west_events = X<2 ? local_tap[N+R] : 4'd0;
    wire [2:0] east, west;''')
        src = src.replace('PRESENT & ~HORIZ',
                          "PRESENT & (~HORIZ | (X<2 ? {{(SIZE*8-12){1'b0}},12'h888} : {SIZE*8{1'b0}}))")
        src = src.replace("ss<3 ? {7'd0,east}", "ss<3 ? {3'd0,west_events,east}")
    else:
        src = src.replace("30'd0,row_events[R]", "42'd0")
    boundaries = [] if northwest else [
        ('west', range(3, 6)), ('north', range(6, 10)), ('south', range(10, 14))
    ]
    for direction, slots in boundaries:
        bits = []
        for slot in reversed(slots):
            expr = "1'b0"
            for (site, k), event in ports().items():
                if k == slot:
                    expr = f'sg=={site} ? local_tap[N+{event//4}][{event%4}] : {expr}'
            bits.append('('+expr+')')
        src = src.replace(f'else assign {direction}=0;', f'else assign {direction}={{'+','.join(bits)+'};')
    start = src.index('  // Native PE order')
    end = src.index('`endif', start)
    lines = ['  wire [11:0] pad_sources;']
    for j, p in enumerate(NW if northwest else SIDES):
        c = OWNER[p]
        lines.append(f"  wire [31:0] local_pad_{j} = {{12'd0,incoming[{c}],local_tap[{c}],2'b10}};")
        for bit in range(2):
            pos = 80*(j//2)+52+12*(j%2)+6*bit
            lines.append(f'  assign pad_sources[{2*j+bit}] = local_pad_{j}[edge_cfg_q[{pos}+:5]];')
    return src[:start] + '\n'.join(lines) + '\n' + src[end:]


def pack_local(v, northwest=False):
    from check_local import check
    for reverse in (False, True):
        reason, image = route(v, NW if northwest else SIDES, 'nw' if northwest else EXTRA, reverse)
        if reason == 'pass':
            check(v, image, northwest)
            return image
    return None


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('images', type=Path)
    args = parser.parse_args()
    images = [read(path) for path in args.images.glob('*.hex')]
    if not images:
        parser.error('no images')
    for mode in ('global', 'row', 'switch'):
        for anchors in (EAST, SIDES):
            result = Counter()
            for v in images:
                reason, new = route(v, anchors, mode)
                if reason != 'pass' and mode == 'switch':
                    reason, new = route(v, anchors, mode, True)
                result[reason] += 1
            print(mode, anchors, result, flush=True)
    print('distributed', SIDES, sum(pack_local(v) is not None for v in images), len(images))

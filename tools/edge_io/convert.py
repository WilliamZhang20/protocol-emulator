#!/usr/bin/env python3
"""Convert compiled candidate-4 programs (contract mesh_3x5_sh4tc5_win, io in
grid cells 8 and 11) to the edge-io revision A layout (src/edge_io.v: the
same two io units at the edge, cells 8 and 11 empty).

The conversion is exact or refused: revision A keeps every io function and
its timing, so a program converts when every reference to an io cell can be
rewritten:
  - io cell 8 -> edge unit 0, cell 11 -> unit 1: events and pad fields move
    to cfg_top [288 + 80u, ...);
  - an io pad sink (window-list entry) becomes a direct grid-local select;
    a window wire is resolved to the local it carries;
  - every other cell's sink that read an io event (directly or through a
    window wire) selects the edge unit's entry appended to its list;
  - flags 4c + k of an io cell become 60 + 4u + k.
A pad sink that reads an io event, or a word-network capture of one, has no
revision-A equivalent and refuses the program.

Revision C (a third io unit, 11-bit configuration addresses, nibble
mode) keeps revision A's layout for everything a converted program sets:
the third unit's bits follow and stay 0, and the selector values of E0
and E1 are unchanged. --to mesh_3x5_edgeio_c names a converted program
for it (CFG_BITS covers the third unit). Revision D (C with timers in
cells 8 and 11, unconfigured here) has C's layout: --to mesh_3x5_edgeio_d.

Usage: convert.py [--to CONTRACT] OUT_DIR STEM... (STEM = path without .hex)
"""
import json
import sys
from pathlib import Path

N, COLS = 15, 5
IO_UNIT = {8: 0, 11: 1}
OLD = 'mesh_3x5_sh4tc5_win'
NEW = 'mesh_3x5_edgeio_a'
TOP = 7680
SINKS = {'timer': 6, 'logic': 8, 'crc': 6, 'shifter': 6, 'io': 6}


def kind(c):
    if c in (8, 11):
        return 'io'
    if c in (3, 4, 5, 12, 14):
        return 'timer'
    if c in (7, 9, 10, 13):
        return 'shifter'
    if c == 6:
        return 'crc'
    return 'logic'


def win_cell(g, m):
    return 5 * (g // 4) + (g % 4) + (m % 2) + 5 * (m // 2)


C = {i: i for i in range(15)}
W = {g: 16 + g for g in range(8)}
ITEMS = {
    0: [0, 1, 5, 6, W[0]],
    1: [0, 1, 5, 6, W[0], 2, 7, W[1]],
    2: [1, 2, 6, 7, W[1], 3, 8, W[2]],
    3: [2, 3, 7, 8, W[2], 4, 9, W[3]],
    4: [3, 4, 8, 9, W[3]],
    5: [0, 1, 5, 6, W[0], 10, 11, W[4]],
    6: [0, 1, 5, 6, W[0], 2, 7, W[1], 10, 11, W[4], 12, W[5]],
    7: [1, 2, 6, 7, W[1], 3, 8, W[2], 11, 12, W[5], 13, W[6]],
    8: [2, 3, 7, 8, W[2], 4, 9, W[3], 12, 13, W[6], 14, W[7]],
    9: [3, 4, 8, 9, W[3], 13, 14, W[7]],
    10: [5, 6, 10, 11, W[4]],
    11: [5, 6, 10, 11, W[4], 7, 12, W[5]],
    12: [6, 7, 11, 12, W[5], 8, 13, W[6]],
    13: [7, 8, 12, 13, W[6], 9, 14, W[7]],
    14: [8, 9, 13, 14, W[7]],
}


def entry(c, n):
    """mesh.v sink_entry for the old lists: ('l', cell, k) or ('w', wire)."""
    items = ITEMS[c]
    if n // 4 >= len(items):
        return None
    item, k = items[n // 4], n % 4
    if item < 16:
        return ('l', item, k)
    g = item - 16
    src = 4 * (k // 2) + ((g % 4) ^ 2)
    return ('w', 4 * src + 2 * (g // 4) + k % 2)


def width(c):
    return 6 if 2 + 4 * len(ITEMS[c]) > 32 else 5


def get(v, lo, n):
    return v >> lo & ((1 << n) - 1)


def put(v, lo, n, x):
    mask = ((1 << n) - 1) << lo
    return (v & ~mask) | ((x << lo) & mask)


class Refused(Exception):
    pass


def wire_local(vec, w):
    """The (cell, local) window wire w carries, or None."""
    h = w // 4
    v = get(vec, TOP + 128 + 5 * w, 5)
    if v == 0 or v > 16:
        return None
    m, k = (v - 1) // 4, (v - 1) % 4
    return win_cell(h, m), k


def resolve(vec, c, sel):
    """Selector value of cell c -> ('const', v) or ('local', cell, k)."""
    if sel < 2:
        return ('const', sel)
    e = entry(c, sel - 2)
    if e is None:
        return ('const', 0)
    if e[0] == 'l':
        return ('local', e[1], e[2])
    loc = wire_local(vec, e[1])
    return ('local', *loc) if loc else ('const', 0)


def convert(vec):
    new = vec
    # every non-io cell's sinks
    for c in range(N):
        if kind(c) == 'io':
            continue
        wd = width(c)
        for s in range(SINKS[kind(c)]):
            lo = 512 * c + 192 + wd * s
            sel = get(vec, lo, wd)
            r = resolve(vec, c, sel)
            if r[0] == 'local' and r[1] in IO_UNIT:
                u = IO_UNIT[r[1]]
                n = 4 * len(ITEMS[c]) + 4 * u + r[2]
                if n + 2 >= (1 << wd):
                    raise Refused(f'cell {c} sink {s}: edge entry {n} does not fit {wd} bits')
                new = put(new, lo, wd, n + 2)
    # the io cells -> edge units
    for c, u in IO_UNIT.items():
        base = TOP + 288 + 80 * u
        tile = get(vec, 512 * c + 368, 52)
        new = put(new, base, 52, tile)
        wd = width(c)
        for s in range(4):
            sel = get(vec, 512 * c + 192 + wd * s, wd)
            r = resolve(vec, c, sel)
            if r[0] == 'const':
                v = r[1]
            elif r[1] in IO_UNIT:
                raise Refused(f'io cell {c} pad sink {s} reads an io event')
            else:
                v = 2 + 4 * r[1] + r[2]
            new = put(new, base + 52 + 6 * s, 6, v)
        new = put(new, 512 * c, 512, 0)
    cap = get(vec, TOP + 117, 6)
    if cap != 63 and cap // 4 in IO_UNIT:
        raise Refused('word-network capture of an io event')
    return new


def remap_flags(x):
    if isinstance(x, dict):
        out = {}
        for k, v in x.items():
            if k == 'flag' and isinstance(v, int) and v // 4 in IO_UNIT:
                v = 60 + 4 * IO_UNIT[v // 4] + v % 4
            out[k] = remap_flags(v)
        return out
    if isinstance(x, list):
        return [remap_flags(v) for v in x]
    return x


TOP_BITS = {'mesh_3x5_edgeio_a': 448, 'mesh_3x5_edgeio_c': 528, 'mesh_3x5_edgeio_d': 528}


def main():
    global NEW
    args = sys.argv[1:]
    if args[0] == '--to':
        NEW = args[1]
        assert NEW in TOP_BITS, NEW
        args = args[2:]
    out = Path(args[0])
    out.mkdir(parents=True, exist_ok=True)
    ok = 0
    for stem in args[1:]:
        stem = Path(stem)
        name = stem.name.split('.')[0]
        words = [int(x, 16) for x in Path(f'{stem}.hex').read_text().split()]
        vec = sum(w << (32 * i) for i, w in enumerate(words))
        try:
            new = convert(vec)
        except Refused as e:
            print(f'REFUSED {name}: {e}')
            continue
        nwords = (TOP + TOP_BITS[NEW] + 31) // 32
        (out / f'{name}.{NEW}.hex').write_text(''.join(f'{new >> (32 * i) & 0xffffffff:08x}\n' for i in range(nwords)))
        mesh = remap_flags(json.loads(Path(f'{stem}.mesh.json').read_text()))
        mesh['contract'] = NEW
        if 'params' in mesh:
            mesh['params']['CFG_BITS'] = TOP + TOP_BITS[NEW]
        (out / f'{name}.{NEW}.mesh.json').write_text(json.dumps(mesh, indent=1) + '\n')
        plan = remap_flags(json.loads(Path(f'{stem}.plan.json').read_text()))
        (out / f'{name}.{NEW}.plan.json').write_text(json.dumps(plan, indent=1) + '\n')
        ok += 1
    print(f'{ok} of {len(args) - 1} programs converted to {NEW}')


if __name__ == '__main__':
    main()

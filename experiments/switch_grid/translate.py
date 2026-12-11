#!/usr/bin/env python3
"""Translate compiled rev D programs (contract mesh_3x5_edgeio_d, window
fabric) to the switch-grid variant (mesh.v SWITCH_GRID, contract
mesh_3x5_edgeio_d_sw), at the same placement.

Every sink that reads a PE local (directly or through a window wire) is
re-routed over the 8 switches (mesh.v SWITCH_GRID: 3 tracks per horizontal
link, 2 per vertical link, 6 connection-block outputs per switch, which are
all a sink reads); constants and edge io events stay direct. Every
other bit (tiles, word network, edge io units) is copied unchanged. The
result is checked by evaluating the new switch configuration symbolically:
each sink must resolve to the same source as before.

Usage: translate.py OUT_DIR STEM...   (STEM = path without .hex)
Exit status 1 if any program does not route (it is reported and skipped).
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import decode as D          # noqa: E402  window-fabric decoding
import route2x2 as R        # noqa: E402
import switch8 as S         # noqa: E402  patches R for the 8-switch grid
import cb_study as CB       # noqa: E402  router with a sink predicate

OLD, NEW = 'mesh_3x5_edgeio_d', 'mesh_3x5_edgeio_d_sw'
TOP = 7680
NEW_BITS = TOP + 1168
SW_BASE = TOP + 528
WIN_BASE, WIN_BITS = TOP + 128, 160
T_V = 2
SLOT = {'E': 0, 'W': 3, 'N': 6, 'S': 8, 'L': 10}
STRIDE = 80
EDGE = 3


def cap(n):
    return 6 if n[1] == 'L' else (3 if n[1] in 'EW' else T_V)


def gidx(s):
    return 4 * (s[0] - 1) + (s[1] - 1)


def slot_exists(g, s):
    if s >= 16:
        return False
    if s >= 10:
        return True
    if s < 3:
        return g % 4 < 3
    if s < 6:
        return g % 4 > 0
    if s < 8:
        return g // 4 == 1
    return g // 4 == 0


def cell_has(c, g):
    return any(D.win_cell(g, m) == c for m in range(4))


def sw_list(c):
    """Cell c's source list in the variant (mesh.v sw_entry)."""
    out = [('sw', g, s) for g in range(8) for s in range(10, 16) if cell_has(c, g)]
    return out + [('edge', u, k) for u in range(EDGE) for k in range(4)]


def sw_bits(c):
    return 6 if 2 + len(sw_list(c)) > 32 else 5


def bits(v, lo, n):
    return v >> lo & ((1 << n) - 1)


def put(v, lo, n, x):
    return v & ~(((1 << n) - 1) << lo) | (x << lo)


def resolve_old(vec, c, s):
    """('const', v) | ('local', cell, k) | ('edge', u, k) for sink s of cell c."""
    sb = D.sink_bits(c)
    v = bits(vec, 512 * c + 192 + sb * s, sb)
    if v < 2:
        return ('const', v)
    e = D.entry(c, v - 2)
    if e is None:
        return ('const', 0)
    if e[0] in ('local', 'edge'):
        return e
    w = e[1]
    sel = bits(vec, WIN_BASE + 5 * w, 5)
    if sel == 0 or sel > 16:
        return ('const', 0)
    i = sel - 1
    return ('local', D.win_cell(w // 4, i // 4), i % 4)


def feeder_code(n, m, idx):
    """Selector value of node n's slot when fed by tree node m, track idx."""
    d, dm = n[1], m[1]
    if dm == 'E':
        return 17 + idx
    if dm == 'W':
        return 20 + idx
    assert d == 'L' and dm in 'NS', (n, m)
    return 23 + idx


def translate(vec):
    sinks = {(c, s): resolve_old(vec, c, s) for c in range(15) for s in range(D.NSINK[D.KIND[c]])}
    nets = {}
    for (c, s), r in sinks.items():
        if r[0] == 'local':
            nets.setdefault((r[1], r[2]), set()).add(c)
    R.NODES = S.TRACKS + S.LN
    trees = CB.route(nets, cap, CB.readable('B'), S.TRACKS + S.LN, S.succ) if nets else {}
    if trees is None:
        return None
    use, code = {}, {}
    for net, tree in trees.items():
        for n in sorted(tree):
            use.setdefault(n, []).append(net)
    index = {(n, net): i for n, lst in use.items() for i, net in enumerate(lst)}
    assert all(len(lst) <= cap(n) for n, lst in use.items())
    for net, tree in trees.items():
        src, k = net
        for n in tree:
            preds = [m for m in tree if n in R.succ(m)]
            if preds:
                m = preds[0]
                code[(n, index[(n, net)])] = feeder_code(n, m, index[(m, net)])
            else:
                g = gidx(n[0])
                mem = [D.win_cell(g, x) for x in range(4)].index(src)
                code[(n, index[(n, net)])] = 1 + 4 * mem + k
    out = vec & ((1 << NEW_BITS) - 1)
    for w in range(WIN_BITS):
        out &= ~(1 << (WIN_BASE + w))
    for (n, i), v in code.items():
        g = gidx(n[0])
        out = put(out, SW_BASE + STRIDE * g + 5 * (SLOT[n[1]] + i), 5, v)
    for c in range(15):
        lst, nb, ob = sw_list(c), sw_bits(c), D.sink_bits(c)
        ns = D.NSINK[D.KIND[c]]
        out = put(out, 512 * c + 192, max(nb, ob) * ns, 0)
        for s in range(ns):
            r = sinks[(c, s)]
            if r[0] == 'const':
                v = r[1]
            elif r[0] == 'edge':
                v = 2 + lst.index(('edge', r[1], r[2]))
            else:
                tree = trees[(r[1], r[2])]
                cand = [n for n in sorted(tree) if n[1] == 'L' and n[0] in R.corners(c)]
                n = cand[0]
                g = gidx(n[0])
                v = 2 + lst.index(('sw', g, SLOT[n[1]] + index[(n, (r[1], r[2]))]))
            out = put(out, 512 * c + 192 + nb * s, nb, v)
    return out, sinks


def check(out, sinks):
    """Evaluate the variant's configuration symbolically: every sink must
    resolve to what it read in the window fabric."""
    memo = {}

    def slot_value(g, s):
        if (g, s) in memo:
            return memo[(g, s)]
        v = bits(out, SW_BASE + STRIDE * g + 5 * s, 5)
        if not slot_exists(g, s) or v == 0 or v > 24:
            r = ('const', 0)
        elif v <= 16:
            r = ('local', D.win_cell(g, (v - 1) // 4), (v - 1) % 4)
        else:
            a = v - 17
            col, row = g % 4, g // 4
            if a < 3:
                r = slot_value(g - 1, 0 + a) if col > 0 and (s < 3 or s >= 6) else ('const', 0)
            elif a < 6:
                r = slot_value(g + 1, 3 + a - 3) if col < 3 and (3 <= s < 6 or s >= 6) else ('const', 0)
            else:
                ok = s >= 10
                r = (slot_value(g + 4, 6 + a - 6) if row == 0 else slot_value(g - 4, 8 + a - 6)) if ok else ('const', 0)
        memo[(g, s)] = r
        return r

    bad = []
    for (c, s), want in sinks.items():
        lst, nb = sw_list(c), sw_bits(c)
        v = bits(out, 512 * c + 192 + nb * s, nb)
        if v < 2:
            got = ('const', v)
        elif v - 2 >= len(lst):
            got = ('const', 0)
        else:
            e = lst[v - 2]
            got = slot_value(e[1], e[2]) if e[0] == 'sw' else e
        if got != want:
            bad.append(((c, s), want, got))
    return bad


def main():
    out_dir = Path(sys.argv[1])
    out_dir.mkdir(parents=True, exist_ok=True)
    failed = []
    for stem in sys.argv[2:]:
        stem = Path(stem)
        name = stem.name.split('.')[0]
        vec = D.load(str(stem))
        r = translate(vec)
        if r is None:
            print(f'  NO ROUTE {name} ({stem.parent.name})')
            failed.append(name)
            continue
        new, sinks = r
        bad = check(new, sinks)
        assert not bad, (name, bad[:5])
        mesh = json.loads(Path(str(stem) + '.mesh.json').read_text())
        if any(s['port'] in ('reader2', 'writer2') for s in mesh['streams'].values()):
            assert mesh['params'].get('STREAMS2'), f'{stem}: missing second-stream selectors'
            new |= 1 << (TOP + 125)
        words = (NEW_BITS + 31) // 32
        base = out_dir / f'{name}.{NEW}'
        Path(str(base) + '.hex').write_text(''.join(f'{new >> (32 * i) & 0xffffffff:08x}\n' for i in range(words)))
        mesh['contract'] = NEW
        mesh['params']['CFG_BITS'] = NEW_BITS        # the switch grid's bits follow the window fabric's
        Path(str(base) + '.mesh.json').write_text(json.dumps(mesh, indent=1))
        Path(str(base) + '.plan.json').write_text(Path(str(stem) + '.plan.json').read_text())
        print(f'  ok {name}: {sum(1 for x in sinks.values() if x[0] == "local")} routed sinks')
    print(f'{len(sys.argv) - 2 - len(failed)} translated, {len(failed)} not routed: {failed}')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())

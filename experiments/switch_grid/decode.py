"""Decode compiled mesh programs (edge-io rev D) into source->sink connections,
using a Python copy of mesh.v's sink_items / sink_entry / window wiring."""
import json, sys, collections
from pathlib import Path
ROWS, COLS, N = 3, 5, 15
END = 31
C = list(range(15)); W = list(range(16, 24)); E = [24, 25, 26]
ITEMS = {
 0: [0,1,5,6,16,24,25], 1: [0,1,5,6,16,2,7,17,24,25,26], 2: [1,2,6,7,17,3,8,18,24,25,26],
 3: [2,3,7,8,18,4,9,19,24,25,26], 4: [3,4,8,9,19,24,25], 5: [0,1,5,6,16,10,11,20,24,25,26],
 6: [0,1,5,6,16,2,7,17,10,11,20,12,21,24,25], 7: [1,2,6,7,17,3,8,18,11,12,21,13,22,24,25],
 8: [2,3,7,8,18,4,9,19,12,13,22,14,23,24,25], 9: [3,4,8,9,19,13,14,23,24,25,26],
 10: [5,6,10,11,20,24,25], 11: [5,6,10,11,20,7,12,21,24,25,26], 12: [6,7,11,12,21,8,13,22,24,25,26],
 13: [7,8,12,13,22,9,14,23,24,25,26], 14: [8,9,13,14,23,24,25]}
def entry(c, n):
    items = ITEMS[c]
    if n // 4 >= len(items): return None
    item, k = items[n // 4], n % 4
    if item < 16: return ('local', item, k)
    if item >= 24: return ('edge', item - 24, k)
    g = item - 16
    src = 4 * (k // 2) + ((g % 4) ^ 2)
    return ('wire', 4 * src + 2 * (g // 4) + k % 2)
def sink_bits(c):
    count = 4 * len(ITEMS[c])
    return 6 if 2 + count > 32 else 5
def win_cell(g, m): return 5 * (g // 4) + (g % 4) + (m % 2) + 5 * (m // 2)
KIND = {0:'logic',1:'logic',2:'logic',3:'timer',4:'timer',5:'timer',6:'crc',7:'shifter',8:'timer',
        9:'shifter',10:'shifter',11:'timer',12:'timer',13:'shifter',14:'timer'}
NSINK = {'logic': 8, 'timer': 3, 'shifter': 6, 'crc': 6}
def bits(v, lo, n): return v >> lo & ((1 << n) - 1)
def rc(c): return divmod(c, COLS)
def decode(vec):
    conns = []
    top = 7680
    for c in range(N):
        sb = sink_bits(c)
        for s in range(NSINK[KIND[c]]):
            v = bits(vec, 512 * c + 192 + sb * s, sb)
            if v < 2: continue
            e = entry(c, v - 2)
            if e is None: conns.append((c, s, 'bad', None, None)); continue
            if e[0] == 'local':
                conns.append((c, s, 'local', e[1], e[2]))
            elif e[0] == 'edge':
                conns.append((c, s, 'edge', e[1], e[2]))
            else:
                w = e[1]; sel = bits(vec, top + 128 + 5 * w, 5)
                h = w // 4
                if sel == 0 or sel > 16: conns.append((c, s, 'wire-none', w, None)); continue
                i = sel - 1
                conns.append((c, s, 'wire', win_cell(h, i // 4), i % 4))
    # edge io pad sinks: 80 bits per unit at top+288; decoded by edge_io; skipped (global, any local)
    return conns
def load(stem):
    words = [int(x, 16) for x in Path(stem + '.hex').read_text().split()]
    return sum(w << (32 * i) for i, w in enumerate(words))
if __name__ == '__main__':
    root = Path('/home/wzhang20/Documents/pe-edgeio-c/experiments/grid_fabric/reorg')
    stems = sorted(str(p)[:-4] for d in ('compiled', 'compiled_nibble') for p in (root / d).glob('*.mesh_3x5_edgeio_d.hex'))
    dist = collections.Counter(); kinds = collections.Counter(); per = []
    for st in stems:
        cs = decode(load(st))
        far = 0; wires = 0; used_cells = set()
        for c, s, k, x, l in cs:
            kinds[k] += 1
            if k in ('local', 'wire'):
                (r0, c0), (r1, c1) = rc(c), rc(x)
                d = max(abs(r0 - r1), abs(c0 - c1)); dist[(k, d)] += 1; far = max(far, d)
                wires += k == 'wire'; used_cells |= {c, x}
        per.append((Path(st).name.split('.')[0], len(cs), wires, far, len(used_cells)))
    print('programs', len(stems)); print('connection kinds', dict(kinds))
    print('distance (chebyshev) by kind', sorted(dist.items()))
    print('programs using window wires', sum(1 for p in per if p[2]), '; max distance per program', collections.Counter(p[3] for p in per))
    print('connections per program: min/median/max', min(p[1] for p in per), sorted(p[1] for p in per)[len(per)//2], max(p[1] for p in per))
    json.dump(per, open(Path(__file__).with_name('per_program.json'), 'w'))

"""Count resources and lower private static timer ticks in GRID15 images."""
from collections import Counter
from pathlib import Path
import sys
from paths import ROOT
from check_local import decode
from fixtures import convert
from pe_usage import SITES, counts
from study import read


def pairs(v):
    decoded = decode(v, False)
    refs = Counter(val for key, val in decoded.items() if key != 'pads')
    for _, pair in decoded['pads']:
        refs.update(pair)
    # Split pad taps aren't represented by the legacy route decoder.
    if v >> (330*8) & 0x0080_0080:
        return
    for sh in SITES['shifter']:
        s = 512*sh + 192
        tick = decoded[s+5]
        if not isinstance(tick, int) or tick % 4 != 2:
            continue
        timer = tick // 4
        if timer not in SITES['timer'] or sum(refs[tick+i] for i in range(4)) != 1:
            continue
        t = 512*timer + 192
        first, period, mode = (v >> (512*timer+368+16*i) & 65535 for i in range(3))
        if mode or not (0 < first < 256 and 0 < period < 256):
            continue
        if decoded[t+10] or decoded[t+5] != 4*sh+3:
            continue
        active = decoded[t] == 4*sh+5
        if not active and decoded[t] != decoded[s]:
            continue
        yield sh, timer, first | period << 8 | active << 16


def fuse(v, _mode=None):
    for sh, timer, pace in pairs(v):
        if v >> (512*sh+96) & 0xffffff:
            raise ValueError('occupied pace configuration')
        v |= pace << (512*sh+96)
        v &= ~(31 << (512*sh+197))
        v &= ~((0x7fff << 192 | 0xffffffffffffffff << 368) << (512*timer))
    return v


def report(src):
    rows = Counter()
    for path in src.glob('*.hex'):
        v = read(path)
        logic, timers, shifts = counts(path)
        n = len(list(pairs(v)))
        assert fuse(fuse(v)) == fuse(v)
        rows[logic, timers, shifts, n] += 1
    total = sum(rows.values())
    def accumulate(fn):
        return sum(fn(*key)*n for key, n in rows.items())
    print(src.name, total, 'images, fused', accumulate(lambda l,t,s,n:n),
          'in', accumulate(lambda l,t,s,n:n>0), 'images')
    for enabled in (False, True):
        occupancy = Counter()
        for (l,t,s,n), count in rows.items():
            occupancy[t+s-enabled*n] += count
        print('fusion', enabled, 'over 11', sum(c for k,c in occupancy.items() if k>11),
              'mean PEs', round(accumulate(lambda l,t,s,n:l+t+s-enabled*n)/total,3),
              'serial occupancy', sorted(occupancy.items()))


if __name__ == '__main__':
    report(Path(sys.argv[1]))

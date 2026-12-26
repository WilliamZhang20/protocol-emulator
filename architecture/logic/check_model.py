"""Exercise every LUT30 selector combination, checking the independent bit encoding."""
from pathlib import Path
from random import Random
import sys

from peak import family

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from architecture.logic.datapath import datapath
from architecture.logic.isa import assemble, encode, truth_table
from architecture.logic.tile import Step, cycle


def check():
    py = family.PyFamily()
    lut = datapath(py)()
    rand = Random(0x30)
    pins = [(1, 10, 17, 18), (2, 4, 9, 11),
            (3, 5, 6, 7, 8, 11, 13, 14), (0, 7, 10, 12, 14, 15, 16, 19)]
    for config in range(8192):
        pool, truth = rand.getrandbits(20), rand.getrandbits(16)
        address = 0
        for i, (bits, shift) in enumerate(zip(pins, (0, 2, 4, 7))):
            bit = bits[(config >> shift) % len(bits)]
            address |= ((pool >> bit) & 1) << i
        enable = ((pool & 63) * 2 + 1) >> (config >> 10) & 1
        expected = (truth >> address & 1) | enable << 1
        got = lut(py.BitVector[20](pool), py.BitVector[30](config << 16 | truth))
        assert int(got) == expected, (config, pool, truth, expected, got)
    print('LUT30 passed 8192 selector combinations')


def check_tile():
    # A XOR B, enabled by physical input 0. The second LUT sees rotated data.
    table = truth_table(lambda a, b, c, d: a ^ b)
    assert table == 0x6666
    xor = encode(table, pins=('in1', 'in2', 'in3', 'in0'), enable='in0')
    cfg = assemble([xor, xor])
    assert cycle(cfg, 0b011) == Step(1, 0, 0)
    assert cycle(cfg, 0b101, q=1) == Step(3, 1, 0)
    assert cycle(cfg, 0, q=3, h=10, hw=True, hmask=3, hdata=5) == Step(3, 3, 9)
    # Disabled registers still load the programmed initial bit on stop.
    preset = assemble([encode(0, enable='never', initial=1)])
    assert cycle(preset, 0, run=False, h=15) == Step(1, 0, 0)
    extra = assemble([encode(0xffff, enable='in4')], alternate=True, adjacent_outputs=1)
    assert cycle(extra, 1 << 4).next_q == 0
    assert cycle(extra, 1 << 6, q=2) == Step(1, 3, 0)
    # Wide Q4 selects LUT6, while output 0 exposes the previous Q4.
    high = encode(0xffff)
    wide = assemble([high, 0, 0, 0, 0, 0, high], upper_outputs=1, wide=True)
    assert cycle(wide, 0, q=16) == Step(81, 1, 0)
    assert cycle(wide, 0, q=16, run=False) == Step(1, 1, 0)
    assert cycle(wide, 0, q=16, rst_n=False) == Step(0, 1, 0)
    for invalid in (lambda: encode(0, pins=('q0', 'q3', 'q1', 'q4')),
                    lambda: encode(0x10000), lambda: assemble([0] * 9)):
        try:
            invalid()
        except ValueError:
            continue
        raise AssertionError('accepted an invalid instruction')
    print('Paired tile passed rotation, write, stop, wide and reset traces')


if __name__ == '__main__':
    check()
    check_tile()

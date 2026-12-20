"""Exercise every LUT30 selector combination, checking the independent bit encoding."""
from random import Random

from datapath import datapath, family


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


if __name__ == '__main__':
    check()

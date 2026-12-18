"""Compare the PEak Python family with an integer model of a serial step."""
from itertools import product
from random import Random

from datapath import datapath, family


def check():
    py = family.PyFamily()
    step = datapath(py)()
    word = py.BitVector[32]
    rng = Random(0xC3C)
    count = 0
    for width in range(1, 33):
        mask = (1 << width) - 1
        top = 1 << (width - 1)
        for add, drop, init, absorb, emit, carry in product(range(2), repeat=6):
            # Include stale high bits after a width change.
            crc, poly = rng.getrandbits(32), rng.getrandbits(32)
            data, ones, rst_n = (rng.getrandbits(1) for _ in range(3))
            folded = (crc + 1) & mask if carry else crc
            pending = 0
            if init:
                nxt = mask if ones else 0
            elif absorb and add:
                total = (crc & 1) + data + carry
                nxt = ((crc >> 1) | ((total % 2) << (width - 1))) & mask
                pending = 0 if drop else total // 2
            elif absorb:
                xor = poly if (bool(crc & top) != data) else 0
                nxt = ((crc << 1) ^ xor) & mask
            elif emit:
                nxt = folded >> 1 if add else (crc << 1) & mask
            else:
                nxt, pending = crc, carry if add else 0
            tail = (nxt & 1) ^ pending if add else rst_n and bool(nxt & top)
            controls = data, carry, add, drop, init, ones, absorb, emit, rst_n
            result = step(word(crc), word(poly), word(mask), word(top),
                          *map(py.Bit, controls))
            expected = nxt | (folded << 32) | (pending << 64) | (tail << 65)
            assert int(result) == expected, (width, crc, poly, controls)
            count += 1
    print(f'CRC step passed {count} cases')


if __name__ == '__main__':
    check()

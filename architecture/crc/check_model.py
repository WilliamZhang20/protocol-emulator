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
        for serial, add, drop, init, absorb, emit, carry in product(range(2), repeat=7):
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
                xor = poly if (bool(crc & top and not serial) != data) else 0
                nxt = ((crc << 1) ^ xor) & mask
            elif emit:
                nxt = folded >> 1 if add else (crc << 1) & mask
            else:
                nxt, pending = crc, carry if add else 0
            tail = (nxt & 1) ^ pending if add else rst_n and bool(nxt & top)
            controls = serial, data, carry, add, drop, init, ones, absorb, emit, rst_n
            result = step(word(crc), word(poly), word(mask), word(top),
                          *map(py.Bit, controls))
            expected = nxt | (folded << 32) | (pending << 64) | (tail << 65)
            assert int(result) == expected, (width, crc, poly, controls)
            count += 1
    print(f'CRC step passed {count} cases')


def check_streams():
    """Check multi-bit uses of the same hardware with no datapath changes."""
    py = family.PyFamily()
    step = datapath(py)()
    word = py.BitVector[32]

    def absorb(width, poly, payload):
        mask = (1 << width) - 1
        state = 0
        for byte in payload:
            for pos in reversed(range(8)):
                data = (byte >> pos) & 1
                controls = 0, data, 0, 0, 0, 0, 0, 1, 0, 1
                result = step(word(state), word(poly), word(mask), word(1 << (width - 1)),
                              *map(py.Bit, controls))
                state = int(result) & 0xffffffff
        return state

    # Check values for ASCII 123456789 from the RevEng CRC catalogue.
    for width, poly, expected in [(7, 0x09, 0x75), (8, 0x07, 0xf4), (15, 0x4599, 0x059e)]:
        assert absorb(width, poly, b'123456789') == expected, width
    for byte in range(256):
        assert absorb(1, 1, bytes([byte])) == bin(byte).count('1') % 2, byte
    print('CRC streams passed MMC, SMBus, CAN and all 256 byte parity cases')


if __name__ == '__main__':
    check()
    check_streams()

"""Check the experimental bank tap against an independent byte CRC."""
import zlib

from peak import family
from experiments.row_memory.edge_crc import edge_crc


def reverse(x):
    return int(f'{x:032b}'[::-1], 2)


def check():
    f = family.PyFamily()
    bv = f.BitVector
    step = edge_crc(f)()
    for route in range(1, 4):
        def tick(state, events=0, data=0, clear=False):
            return int(step(f.Bit(clear), bv[2](route), bv[3](events), bv[24](data),
                            bv[32](0x04c11db7), bv[32](0xffffffff), bv[45](state)))
        state = tick(0, 7, clear=True)
        for i, byte in enumerate(b'123456789'):
            mask = 1 << (route-1)
            data = 0xffffff ^ ((255-byte) << (8*(route-1)))
            state = tick(state, 7, data)
            assert tick(state, mask) >> 44
            for _ in range(7):
                state = tick(state, 7 ^ mask, 0xffffff)
            assert state >> 40 == 1
            assert reverse(tick(state) & 0xffffffff) ^ 0xffffffff == zlib.crc32(b'123456789'[:i+1])
    print('PASS edge CRC on all three input routes')


if __name__ == '__main__':
    check()

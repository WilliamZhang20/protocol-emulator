"""Independent byte oracle and exhaustive host queue transitions."""
from itertools import product
import zlib

from peak import family
from architecture.crc.edge import edge_crc
from architecture.pe.datapath import frame_admission
from architecture.host.capture import host_capture
from architecture.soc.framing import payload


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
    queue = host_capture(f)()
    for held, valid, pop in product(range(2), repeat=3):
        ready, capture, occupied = map(int, queue(*map(f.Bit, (1,1,held,valid,pop))))
        before = [i for i, present in enumerate((held,valid)) if present]
        after = ([int(capture)] if occupied else []) + ([1] if valid and not ready else [])
        assert after == before[pop:]
        assert int(frame_admission(f)()(f.Bit(1), f.Bit(valid), f.Bit(ready)))
    frame = payload(f)()
    for mode, shift, prefix, mask in product(range(256),range(8),(0,3,5),(0x52,0xad)):
        data, raw = (mode*37+shift)%256, 0xb16d
        tx = int(f'{data:08b}'[::-1],2) if mode & 1 else data
        fill = int(not prefix & 4)
        enabled = mask >> shift & 1 if mode & 128 and shift else mode >> 4 & 1
        suffix = (bin(data).count('1') ^ (mode>>5)) & 1 if enabled else fill
        width = 2 if mode & 8 else 1
        bits = 7-width
        expected = ((prefix & ((1<<width)-1)) << (16-width) | tx << (bits+1) |
                    suffix << bits | fill*((1<<bits)-1)) if mode & 2 else (tx<<8 | 128)
        rx = raw >> (2 if mode & 8 else 1 if mode & 4 else 0) & 255
        if mode & 1:
            rx = int(f'{rx:08b}'[::-1],2) >> (shift if mode & 128 else 0)
        value = frame(bv[8](data),bv[8](mode),bv[3](shift),bv[16](raw),
                      f.Bit(0),bv[4](8),f.Bit(1),bv[8](prefix),bv[8](mask))
        assert int(value) == (rx<<16 | expected)
    print('PASS CRC, host capture and configurable framing')


if __name__ == '__main__':
    check()

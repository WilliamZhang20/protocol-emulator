"""Independent byte oracle and exhaustive host queue transitions."""
from itertools import product
import zlib

from peak import family
from architecture.grid12.crc.edge import edge_crc
from architecture.grid12.pe.datapath import host_capture, frame_admission, uart_trailer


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
    for initial, width, parity in product(range(2), (0,10,11), range(2)):
        bit = uart_trailer(f)()(f.Bit(1), bv[3]((-width)%8), f.Bit(initial), f.Bit(parity))
        assert int(bit) == (parity if (width == 11 if width else initial) else 1)
    print('PASS edge CRC-32, collision, bypass, simultaneous pop/refill and UART trailer')


if __name__ == '__main__':
    check()

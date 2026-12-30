"""Independent byte oracle and exhaustive host queue transitions."""
from itertools import product

from peak import family
from architecture.serial_pe.datapath import frame_admission
from architecture.io.capture import host_capture
from architecture.serial_pe.framing import payload


def check():
    f = family.PyFamily()
    bv = f.BitVector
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
                      f.Bit(0),bv[4](8),f.Bit(1),bv[8](prefix),bv[8](mask),bv[3](shift))
        assert int(value) == (rx<<16 | expected)
    print('PASS host capture and configurable framing')


if __name__ == '__main__':
    check()

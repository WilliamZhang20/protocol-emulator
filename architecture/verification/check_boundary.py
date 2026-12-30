"""Independent pad, host arbiter and programmable packet-format oracles."""
from itertools import product
from random import Random

from architecture.programming.stage import byte_enable, static_byte
from architecture.io.pads import chip_pads, reset_control
from architecture.memory.arbiter import access
from architecture.memory.descriptors import packets as packet_queue
from architecture.io.packet_policy import header, ingress, verdict
from architecture.verification.check_paging import call


def ports():
    rng = Random(0x771)
    control = call(reset_control)
    for rst_n, ena, released in product(range(2), repeat=3):
        assert control(rst_n, ena, released) == (1 + 2*released if rst_n and ena else 0)
    pad, bus = call(chip_pads), call(access)
    enable, isolate = call(byte_enable), call(static_byte)
    for address in range(2048):
        assert enable(1,address,address) and not enable(0,address,address)
        assert not enable(1,address,address ^ (1 << rng.randrange(11)))
        byte = rng.randrange(256)
        assert isolate(1,byte) == 0 and isolate(0,byte) == byte
        narrow = address & 1
        ui, uio, data, host, od, levels, drive, output = [rng.randrange(256) for _ in range(8)]
        half = data & 15
        pins = ((ui & 240) if narrow else 240) | ((uio >> 4) & 14) | (uio & 1)
        oe = (drive & ~host) | (host & ~(od & levels))
        tx = (output & ~host) | (host & levels)
        read = ((tx | ~oe) & 240) | half if narrow else data
        def physical(x):
            return (x & 1) | ((x & 14) << 4)
        expected = pins | read << 8 | physical(tx) << 16 | physical(oe) << 24
        args = (narrow, ui, uio, data, half, host, od, levels, drive, output)
        assert pad(1, *args) == expected
        assert pad(0, *args) == pins
    for request, write, code, wait in product(range(2), repeat=4):
        got = bus(request,write,876,code,wait,1833)
        assert got & 1 == (code or (request and not wait))
        assert got >> 1 & 1 == (write and not code)
        assert got >> 2 == (1833 if code else 876)


def received_byte():
    """Drive every combination of transfer, gate, backpressure and delimiter."""
    receive, classify = call(ingress), call(header)
    for run, offered, gated, opened, space, learn, pending, capture, valid, boundary in product(
            range(2), repeat=10):
        transfer = offered and (not pending if gated else space)
        take = run and transfer
        sample = 0xa6
        data = 0x59
        rx = receive(run, transfer, learn, gated, opened, space, data, 255, data,
                     pending, 0, capture, sample, 0x45)
        assert rx & 3 == take
        assert (rx >> 2) & 1 == (take and learn)
        assert (rx >> 3) & 1 == ((take and gated and opened) or (run and pending and not space))
        assert (rx >> 4) & 1 == (run and capture)
        assert (rx >> 5) & 255 == (data if take else sample)
        assert rx >> 13 == (sample if run and capture else 0x45)
        result = classify(run, 0, 1, boundary, transfer, boundary, 0, 0, 0, valid,
                          data, 0, 0, 0, 0, 0, 0, 0, 0)
        assert (result >> 6) & 1 == (run and not boundary and (transfer or valid))


def stalled_boundary():
    step = call(packet_queue)
    for delay in (1, 2, 9):
        for fault in range(delay + 1):
            state = 0
            def cycle(accepted=0, boundary=0, blocked=0, bad=0, pop=0):
                nonlocal state
                flags = [(state >> i) & 1 for i in range(15, 18)]
                state = step(0, accepted, boundary, blocked, bad, pop, state & 7,
                             state >> 14 & 1, state >> 3 & 2047, *flags, state >> 18)
            cycle(accepted=1)
            for i in range(delay):
                cycle(boundary=i == 0, blocked=1, bad=i == fault)
                assert state & 7 == 0
            cycle(accepted=1, bad=fault == delay)
            assert state & 7 == 1 and state >> 18 & 4095 == 2048 + 2
            cycle(accepted=1, boundary=1, pop=1)
            assert state & 7 == 1 and state >> 18 & 4095 == 3


def packets():
    step = call(verdict)
    for prefix, reply, minimum, early, idle, classes, bounds, fixed in (
        (128,210,48,16,0,0x6c,0xb3,3), (37,95,11,7,2,0x87,0x85,6)
    ):
        rules = int.from_bytes(bytes([prefix,reply,minimum | idle<<6,early,
                                      classes,bounds,fixed | 0x50,255]),'little')
        def check(data=0, pos=0, kind=0, last=False, width=minimum, active=False):
            return step(1,1,1,1,idle,active,1,1,data,last,0,0,width,0,pos,kind,0,0,1,rules)
        for byte in range(256):
            assert check(byte) >> 9 & 1 == (byte != prefix)
            assert check(byte,1) >> 14 & 3 == (classes >> (2*(byte%4)) & 3)
            assert check(byte,1,last=True) >> 20 == (byte == reply)
        for pos in range(2,16):
            assert check(pos=pos,kind=1,last=True) & 1 == (not bounds%16 <= pos <= bounds//16)
            assert check(pos=pos,kind=3,last=True) & 1 == (pos != fixed)
        for width in range(64):
            assert check(reply,1,last=True,width=width) >> 1 & 1 == (width < minimum)
            assert check(prefix,width=width,active=True) >> 9 & 1 == (width >= early)


if __name__ == '__main__':
    ports()
    received_byte()
    packets()
    stalled_boundary()
    print('PASS pad ownership, host return isolation and two independent packet formats')

"""Prove PEak steps against independent arithmetic and selection rules."""
from pathlib import Path
import sys

from peak import family
from pysmt.shortcuts import Solver
import z3 as z

# Qualify the I/O model to avoid Python's built-in io module.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from architecture.io.datapath import datapath as io_event
from architecture.dma.arbiter import arbiter
from architecture.grid.datapath import datapath as track
from architecture.timer.events import events
from architecture.crc.datapath import datapath
from architecture.shifter.positions import positions


def check(actual, expected, label):
    with Solver(name='z3') as bridge:
        expr = bridge.converter.convert(actual.value)
    solver = z.Solver()
    solver.add(expr != expected)
    status = solver.check()
    if status != z.unsat:
        raise ValueError((label, solver.model() if status == z.sat else status))


def shifter(f):
    names = 'index first last'
    index, first, last = z.BitVecs(names, 4)
    reverse, advance = z.Bools('reverse advance')
    actual = positions(f)()(*(f.BitVector[4](name=n) for n in names.split()),
                            f.Bit(name='reverse'), f.Bit(name='advance'))
    after = index + z.If(advance, z.BitVecVal(1, 4), z.BitVecVal(0, 4))
    rx = z.If(reverse, last-index, index-first)
    tx = z.If(reverse, last-after, after-first)
    check(actual, z.Concat(tx, rx), 'shifter')
    print('PASS shifter RX/TX addresses')


def crc_step(f):
    names = 'serial data carry additive drop init ones absorb emit rst_n'
    serial, data, carry, add, drop, init, ones, absorb, emit, rst = z.Bools(names)
    crc, poly = z.BitVecs('crc poly', 32)
    step = datapath(f)()
    word = f.BitVector[32]
    controls = [f.Bit(name=n) for n in names.split()]

    def digit(b):
        return z.If(b, z.BitVecVal(1, 32), z.BitVecVal(0, 32))

    total = (crc & 1) + digit(data) + digit(carry)
    for width in range(1, 33):
        mask, top = (1 << width)-1, 1 << (width-1)
        actual = step(word(name='crc'), word(name='poly'), word(mask), word(top), *controls)
        folded = z.If(carry, (crc+1) & mask, crc)
        pending = z.And(add, z.Not(init), z.If(absorb, z.And(z.Not(drop), z.UGE(total, 2)),
                                               z.And(z.Not(emit), carry)))
        feedback = z.Xor(data, z.And(z.Not(serial), (crc & top) != 0))
        polynomial = (crc << 1) ^ z.If(feedback, poly, 0)
        summed = z.LShR(crc, 1) | ((total & 1) << (width-1))
        update = z.If(add, summed, polynomial) & mask
        drain = z.If(add, z.LShR(folded, 1), (crc << 1) & mask)
        nxt = z.If(init, digit(ones)*mask, z.If(absorb, update, z.If(emit, drain, crc)))
        tail = z.If(add, z.Xor((nxt & 1) != 0, pending), z.And(rst, (nxt & top) != 0))
        flags = z.Extract(1, 0, digit(tail)*2 + digit(pending))
        check(actual, z.Concat(flags, folded, nxt), f'CRC width {width}')
    print('PASS CRC and additive step, widths 1 through 32')


def grid(f):
    taps, arrivals, code = z.BitVec('taps', 4), z.BitVec('arrivals', 10), z.BitVec('code', 4)
    actual = track(f)()(f.BitVector[4](name='taps'), f.BitVector[10](name='arrivals'),
                        f.BitVector[4](name='code'))
    # Codes 0 and 15 disconnect. All 14 data wires may vary independently.
    vector = z.Concat(z.BitVecVal(0, 1), arrivals, taps, z.BitVecVal(0, 1))
    expected = (z.LShR(vector, z.ZeroExt(12, code)) & 1) != 0
    check(actual, expected, 'GRID15 track')
    print('PASS GRID15 switches for arbitrary simultaneous arrivals')


def dma(f):
    req, upper = z.BitVecs('req upper', 5)
    enable, rst = z.Bools('enable rst_n')
    actual = arbiter(f)()(f.BitVector[5](name='req'), f.BitVector[5](name='upper'),
                          f.Bit(name='enable'), f.Bit(name='rst_n'))
    eligible = z.If(req & upper != 0, req & upper, req)
    grant = z.If(z.And(enable, rst), eligible & -eligible, 0)
    # A one-hot winner clears the priority mask up to and including itself.
    next_mask = z.If(rst, z.If(grant == 0, upper, -(grant << 1)), 0)
    check(actual, z.Concat(next_mask, grant), 'bank arbitration')
    print('PASS DMA priority, wrap, disable and reset')


def edge(f):
    pins, prev = z.BitVecs('current previous', 8)
    cfg, host = z.BitVec('field', 10), z.Bool('host')
    actual = io_event(f)()(f.BitVector[8](name='current'), f.BitVector[8](name='previous'),
                           f.BitVector[10](name='field'), f.Bit(name='host'))

    def sample(vector, offset):
        index = z.Extract(offset + 2, offset, cfg)
        return (z.LShR(vector, z.ZeroExt(5, index)) & 1) != 0

    mode = z.Extract(4, 3, cfg)
    level, old = sample(pins, 0), sample(prev, 0)
    fired = z.Or(z.And(mode == 0, level), z.And(mode == 1, level, z.Not(old)),
                 z.And(mode == 2, old, z.Not(level)), z.And(mode == 3, host))
    allowed = z.Or(cfg & 256 == 0, sample(pins, 5) != (cfg & 512 != 0))
    check(actual, z.And(fired, allowed), 'edge qualifier')
    print('PASS I/O transitions, host events and qualifiers')


def timer(f):
    names = 'start stop aux running valid timer_last due'
    start, stop, aux, running, valid, last, due = z.Bools(names)
    mode = z.BitVec('mode', 3)
    fn = mode & 3
    active = z.And(running, z.Not(stop))
    step = z.And(active, z.Or(z.UGE(fn, 2), aux == (fn == 1)))
    flags = [z.And(mode == 7, stop != last),
             z.Or(z.And(fn == 1, z.Not(stop)), z.And(fn == 2, stop)),
             z.And(start, valid, z.Not(running), z.Not(stop)),
             z.And(active, fn == 3, aux), step, z.And(step, due), fn == 2, z.UGE(mode, 4)]
    expected = z.Concat(*[z.If(flag, z.BitVecVal(1, 1), z.BitVecVal(0, 1))
                          for flag in reversed(flags)])
    actual = events(f)()(f.BitVector[3](name='mode'), *(f.Bit(name=n) for n in names.split()))
    check(actual, expected, 'timer events')
    print('PASS timer and counter event decisions')


if __name__ == '__main__':
    smt = family.SMTFamily()
    grid(smt)
    dma(smt)
    edge(smt)
    timer(smt)
    shifter(smt)
    crc_step(smt)

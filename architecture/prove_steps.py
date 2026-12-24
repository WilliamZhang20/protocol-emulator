"""Independent arithmetic specifications for the shifter and CRC PEak steps."""
from peak import family
from pysmt.shortcuts import Solver
import z3 as z

from crc.datapath import datapath
from shifter.positions import positions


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


if __name__ == '__main__':
    smt = family.SMTFamily()
    shifter(smt)
    crc_step(smt)

"""One serial step, specialized for Python simulation and Magma/CIRCT."""
import magma as m
from peak import Peak, family, family_closure


@family_closure
def datapath(family):
    Word = family.BitVector[32]
    Bit = family.Bit
    Result = family.BitVector[66]

    class Datapath(Peak):
        def __call__(self, crc: Word, poly: Word, mask: Word, top: Word,
                     serial: Bit, data: Bit, carry: Bit, additive: Bit, drop: Bit,
                     init: Bit, ones: Bit, absorb: Bit, emit: Bit,
                     rst_n: Bit) -> Result:
            def select(s, a, b):
                bits = Word([s] * 32)
                return (bits & a) | (~bits & b)

            # Polynomial update and parallel one-bit prediction for linked tails.
            shifted = Word([Bit(0)] + list(crc)[:-1])
            msb = (crc & top) != Word(0)
            feedback = (msb & ~serial) ^ data
            absorbed = (shifted ^ (Word([feedback] * 32) & poly)) & mask
            shifted_msb = (shifted & top) != Word(0)
            poly_msb = (poly & top) != Word(0)
            predicted = rst_n & init.ite(ones, absorb.ite(
                shifted_msb ^ (feedback & poly_msb), emit.ite(shifted_msb, msb)))

            # LSB-first addition. Fold pending carry before emitting the sum.
            digit = crc[0] ^ data ^ carry
            cout = (crc[0] & data) | ((crc[0] ^ data) & carry)
            folded = select(carry, (crc + Word(1)) & mask, crc)
            rotated = Word(list(crc)[1:] + [Bit(0)])
            added = (rotated | (Word([digit] * 32) & top)) & mask
            emitted = Word(list(folded)[1:] + [Bit(0)])
            pending = ~init & absorb.ite(cout & ~drop, ~emit & carry)

            # Initialization overrides absorb, which overrides emit.
            initial = mask & Word([ones] * 32)
            update = select(additive, added, absorbed)
            drain = select(additive, emitted, shifted & mask)
            nxt = select(init, initial, select(absorb, update, select(emit, drain, crc)))
            tail = additive.ite(nxt[0] ^ pending, predicted)
            return nxt.concat(folded).concat(family.BitVector[2]([additive & pending, tail]))
    return Datapath


class crc_step(m.Circuit):
    io = m.IO(crc=m.In(m.Bits[32]), poly=m.In(m.Bits[32]), mask=m.In(m.Bits[32]),
              top=m.In(m.Bits[32]), serial=m.In(m.Bit), data=m.In(m.Bit), carry=m.In(m.Bit),
              additive=m.In(m.Bit), drop=m.In(m.Bit), init=m.In(m.Bit),
              ones=m.In(m.Bit), absorb=m.In(m.Bit), emit=m.In(m.Bit),
              rst_n=m.In(m.Bit), result=m.Out(m.Bits[66]))
    io.result @= datapath(family.MagmaFamily())()(io.crc, io.poly, io.mask, io.top,
        io.serial, io.data, io.carry, io.additive, io.drop, io.init, io.ones, io.absorb, io.emit, io.rst_n)


if __name__ == '__main__':
    m.compile('step', crc_step, output='mlir-verilog')

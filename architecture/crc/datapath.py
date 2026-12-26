"""One serial checksum edge. The controller owns the state registers.

Both modes use a low-bit width mask and a one-hot top bit. The low 32
result bits are the next state, then the folded current sum, carry and tail.
"""
from peak import Peak, family, family_closure


@family_closure
def datapath(family):
    Word = family.BitVector[32]
    Bit = family.Bit
    Result = family.BitVector[66]

    def choose(condition, when_true, when_false):
        bits = Word([condition] * 32)
        return (bits & when_true) | (~bits & when_false)

    def polynomial_step(crc, poly, mask, top, serial, data, rst_n, init, ones, absorb, emit):
        """Predict the next MSB in parallel with the full polynomial update."""
        shifted = Word([Bit(0)] + list(crc)[:-1])
        msb = (crc & top) != Word(0)
        feedback = (msb & ~serial) ^ data
        absorbed = (shifted ^ (Word([feedback] * 32) & poly)) & mask

        shifted_msb = (shifted & top) != Word(0)
        poly_msb = (poly & top) != Word(0)
        after_absorb = shifted_msb ^ (feedback & poly_msb)
        after_step = absorb.ite(after_absorb, emit.ite(shifted_msb, msb))
        predicted = rst_n & init.ite(ones, after_step)
        return absorbed, shifted, predicted

    def additive_step(crc, mask, top, data, carry, drop, init, absorb, emit):
        """Add one LSB-first digit and fold any pending carry before emission."""
        digit = crc[0] ^ data ^ carry
        carry_out = (crc[0] & data) | ((crc[0] ^ data) & carry)
        folded = choose(carry, (crc + Word(1)) & mask, crc)
        rotated = Word(list(crc)[1:] + [Bit(0)])
        added = (rotated | (Word([digit] * 32) & top)) & mask
        emitted = Word(list(folded)[1:] + [Bit(0)])
        pending = ~init & absorb.ite(carry_out & ~drop, ~emit & carry)
        return added, emitted, folded, pending

    class Datapath(Peak):
        def __call__(self, crc: Word, poly: Word, mask: Word, top: Word,
                     serial: Bit, data: Bit, carry: Bit, additive: Bit, drop: Bit,
                     init: Bit, ones: Bit, absorb: Bit, emit: Bit,
                     rst_n: Bit) -> Result:
            absorbed, shifted, predicted = polynomial_step(
                crc, poly, mask, top, serial, data, rst_n, init, ones, absorb, emit)
            added, emitted, folded, pending = additive_step(
                crc, mask, top, data, carry, drop, init, absorb, emit)

            # Priority is initialize, absorb, emit, then hold.
            initial = mask & Word([ones] * 32)
            update = choose(additive, added, absorbed)
            drain = choose(additive, emitted, shifted & mask)
            after_emit = choose(emit, drain, crc)
            next_crc = choose(init, initial, choose(absorb, update, after_emit))
            tail = additive.ite(next_crc[0] ^ pending, predicted)
            flags = family.BitVector[2]([additive & pending, tail])
            return next_crc.concat(folded).concat(flags)
    return Datapath

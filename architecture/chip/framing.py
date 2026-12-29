"""Configurable prefix, fill, parity, byte order and receive alignment."""
from peak import Peak, family_closure
from architecture.peak_mux import select


@family_closure
def payload(family):
    """Frame a local TX byte and extract the RX byte at the serial endpoint."""
    Bit = family.Bit
    Byte, Shift, Word, Width, Result = [family.BitVector[n] for n in (8, 3, 16, 4, 24)]

    class Payload(Peak):
        def __call__(
            self,
            data: Byte,
            fmt: Byte,
            shift: Shift,
            raw: Word,
            coded_mode: Bit,
            width: Width,
            more: Bit,
            framing: Byte,
            parity_map: Byte,
        ) -> Result:
            tx = fmt[0].ite(Byte(list(data)[::-1]), data)
            parity = fmt[5]
            for bit in tx:
                parity = parity ^ bit
            dynamic = fmt[7] & (shift != 0)
            use_parity = dynamic.ite(select(list(parity_map), shift), fmt[4])
            fill = ~framing[2]
            trailer = use_parity.ite(parity, fill)
            prefix = Word([fill] * 5 + [trailer] + list(tx) + list(framing[:2]))
            single = Word([fill] * 6 + [trailer] + list(tx) + [framing[0]])
            coded = Word(list(width) + [Bit(0)] * 4 + list(tx))
            normal = Word([Bit(0)] * 7 + [fmt[4] | more] + list(tx))
            frame = fmt[1].ite(fmt[3].ite(prefix, single), coded_mode.ite(coded, normal))
            rx = fmt[3].ite(raw[2:10], fmt[2].ite(raw[1:9], raw[:8]))
            offset = Byte(list(shift) + [Bit(0)] * 5)
            rev = Byte(list(rx)[::-1])
            result = fmt[0].ite(fmt[7].ite(rev >> offset, rev), rx)
            return Result(list(frame) + list(result))

    return Payload

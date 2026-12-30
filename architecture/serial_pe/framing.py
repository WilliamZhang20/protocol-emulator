"""Configurable prefix, fill, parity, byte order and receive alignment."""
from peak import Peak, family_closure
from architecture.primitives.mux import select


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
            tx_shift: Shift,
        ) -> Result:
            tx = fmt[0].ite(Byte(list(data)[::-1]), data)
            parity = fmt[5]
            for bit in tx:
                parity = parity ^ bit
            dynamic = fmt[7] & (tx_shift != 0)
            use_parity = dynamic.ite(select(list(parity_map), tx_shift), fmt[4])
            fill = ~framing[2]
            trailer = use_parity.ite(parity, fill)
            prefix = Word([fill] * 5 + [trailer] + list(tx) + list(framing[:2]))
            single = Word([fill] * 6 + [trailer] + list(tx) + [framing[0]])
            coded = Word(list(width) + [Bit(0)] * 4 + list(tx))
            normal = Word([Bit(0)] * 7 + [fmt[4] | more] + list(tx))
            frame = fmt[1].ite(fmt[3].ite(prefix, single), coded_mode.ite(coded, normal))
            # With extension bits clear the legacy 11 selector still means two.
            low = fmt[2] & (~fmt[3] | framing[3])
            distance = Word([low, fmt[3], framing[4], framing[5]] + [Bit(0)] * 12)
            rx = (raw >> distance)[:8]
            offset = Byte(list(shift) + [Bit(0)] * 5)
            rev = Byte(list(rx)[::-1])
            result = fmt[0].ite(fmt[7].ite(rev >> offset, rev), rx)
            return Result(list(frame) + list(result))

    return Payload


@family_closure
def endpoint(family):
    Bit = family.Bit
    Select, Events, Byte, Result = [family.BitVector[n] for n in (3, 4, 8, 21)]

    class Endpoint(Peak):
        def __call__(self, enabled: Bit, put: Bit, align: Bit, take: Bit,
                     data: Byte, full: Bit, tx_latch: Byte, alignment: Select,
                     events: Events, active: Select, pending: Select, received: Select) -> Result:
            occupied = enabled & (put | (full & ~take))
            payload = enabled.ite(put.ite(data, tx_latch), Byte(0))
            shift = align.ite(Select(0) - Select(data[:3]), alignment)
            # Shift metadata follows the same handoffs as the captured word.
            load, defer, publish, late = events
            launched = load.ite(alignment, active)
            saved = defer.ite(active, pending)
            output = publish.ite(active, late.ite(pending, received))
            fields = (shift, launched, saved, output)
            return Result([occupied] + list(payload) +
                          [bit for field in fields for bit in enabled.ite(field, Select(0))])
    return Endpoint

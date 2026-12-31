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
            # Short frames omit up to three low positions in wire order.
            trim = framing[6:8]
            used = [~(trim[0] | trim[1]), ~trim[1], ~(trim[0] & trim[1])]
            parity = fmt[5]
            for i, bit in enumerate(tx):
                parity = parity ^ (bit & used[i] if i < 3 else bit)
            dynamic = fmt[7] & (tx_shift != 0)
            use_parity = dynamic.ite(select(list(parity_map), tx_shift), fmt[4])
            fill = ~framing[2]
            trailer = use_parity.ite(parity, fill)
            body = [(trim == 0).ite(trailer, fill)]
            for i in range(3):
                omitted = (trim == i + 1).ite(trailer, fill)
                body.append(used[i].ite(tx[i], omitted))
            body.extend(list(tx)[3:])
            prefix = Word([fill] * 5 + body + list(framing[:2]))
            single = Word([fill] * 6 + body + [framing[0]])
            coded = Word(list(width) + [Bit(0)] * 4 + list(tx))
            normal = Word([Bit(0)] * 7 + [fmt[4] | more] + list(tx))
            frame = fmt[1].ite(fmt[3].ite(prefix, single), coded_mode.ite(coded, normal))
            # With extension bits clear the legacy 11 selector still means two.
            low = fmt[2] & (~fmt[3] | framing[3])
            # Reverse extraction starts at distance - alignment. Padding covers
            # negative offsets and the final mask clears bits outside the byte.
            Wide, Count = family.BitVector[23], family.BitVector[5]
            distance = Count([low, fmt[3], framing[4], framing[5], Bit(0)])
            alignment = fmt[7].ite(shift, Shift(list(trim) + [Bit(0)]))
            pad = fmt[0].ite(~alignment, Shift(7))
            start = distance + Count(list(pad) + [Bit(0)] * 2)
            padded = Wide([Bit(0)] * 7 + list(raw))
            rx = (padded >> Wide(list(start) + [Bit(0)] * 18))[:8]
            mask = Byte([~alignment.bvugt(Shift(7-i)) for i in range(8)])
            result = fmt[0].ite(Byte(list(rx)[::-1]) & mask, rx)
            return Result(list(frame) + list(result))

    return Payload


@family_closure
def endpoint(family):
    Bit = family.Bit
    Select, Events, Byte, Result = [family.BitVector[n] for n in (3, 4, 8, 21)]

    class Endpoint(Peak):
        def __call__(self, enabled: Bit, put: Bit, align: Bit, take: Bit,
                     data: Byte, full: Bit, tx_latch: Byte, alignment: Select,
                     events: Events, active: Select, pending: Select) -> Result:
            occupied = enabled & (put | (full & ~take))
            payload = enabled.ite(put.ite(data, tx_latch), Byte(0))
            shift = align.ite(Select(0) - Select(data[:3]), alignment)
            # Shift metadata follows the same handoffs as the captured word.
            load, defer, publish, late = events
            launched = load.ite(alignment, active)
            saved = defer.ite(active, pending)
            output = publish.ite(active, late.ite(pending, Select(0)))
            fields = (shift, launched, saved, output)
            return Result([occupied] + list(payload) +
                          [bit for field in fields for bit in enabled.ite(field, Select(0))])
    return Endpoint


@family_closure
def publish_byte(family):
    """Store the byte selected at completion. A stalled consumer keeps the same byte."""
    Bit, Byte, Events = family.Bit, family.BitVector[8], family.BitVector[4]

    class PublishByte(Peak):
        def __call__(self, enabled: Bit, events: Events, data: Byte, current: Byte) -> Byte:
            publish, late = events[2], events[3]
            return enabled.ite((publish | late).ite(data, current), Byte(0))

    return PublishByte

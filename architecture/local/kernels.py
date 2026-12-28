"""Local GRID12 datapaths. All packed fields are little endian."""

from peak import Peak, family_closure

from architecture.peak_mux import select


@family_closure
def hop(family):
    """Forward one addressed byte per hop. The strobe trails stable data."""
    Bit = family.Bit
    Packet, Site, Result = [family.BitVector[n] for n in (19, 4, 21)]

    class Hop(Peak):
        def __call__(
            self,
            reset_n: Bit,
            run: Bit,
            valid: Bit,
            packet: Packet,
            held: Packet,
            site: Site,
            pending: Bit,
        ) -> Result:
            active = reset_n & ~run
            accept = active & valid & ~packet[18] & (packet[14:18].bvult(Site(12)))
            local = active & pending & ~held[18] & (held[14:18] == site)
            return Result(list(accept.ite(packet, held)) + [accept, local])

    return Hop


@family_closure
def pad_select(family):
    Bit = family.Bit
    Pool, Code = family.BitVector[14], family.BitVector[4]

    class PadSelect(Peak):
        def __call__(self, pool: Pool, code: Code) -> Bit:
            return select([Bit(0), Bit(1)] + list(pool), code)

    return PadSelect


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
        ) -> Result:
            tx = fmt[0].ite(Byte(list(data)[::-1]), data)
            parity = fmt[5]
            for bit in tx:
                parity = parity ^ bit
            even = (fmt[7] & (shift != 0)).ite(shift[0], fmt[4])
            trailer = ~even | parity
            prefix = Word([Bit(1)] * 5 + [parity] + list(tx) + [Bit(0)] * 2)
            uart = Word([Bit(1)] * 6 + [trailer] + list(tx) + [Bit(0)])
            coded = Word(list(width) + [Bit(0)] * 4 + list(tx))
            normal = Word([Bit(0)] * 7 + [fmt[4] | more] + list(tx))
            frame = fmt[1].ite(fmt[3].ite(prefix, uart), coded_mode.ite(coded, normal))
            rx = fmt[3].ite(raw[2:10], fmt[2].ite(raw[1:9], raw[:8]))
            offset = Byte(list(shift) + [Bit(0)] * 5)
            rev = Byte(list(rx)[::-1])
            result = fmt[0].ite(fmt[7].ite(rev >> offset, rev), rx)
            return Result(list(frame) + list(result))

    return Payload


def lane_model(size):
    """One sparse switch or connection mux, with a statically wired input set."""
    assert size in (8, 16, 32)

    @family_closure
    def lane(family):
        Bit = family.Bit
        Pool, Index = family.BitVector[size], family.BitVector[size.bit_length() - 1]

        class Lane(Peak):
            def __call__(self, pool: Pool, code: Index) -> Bit:
                return select(pool, code)

        return Lane

    return lane


def switch_model(layout, corner):
    """Full switch relation, including turn restrictions and corner injection."""
    choices = [
        layout.switch(0 if corner else 1, d, k) for d in range(4) for k in range(layout.widths[d])
    ]

    @family_closure
    def switch(family):
        Bit = family.Bit
        Pool, Code, Tracks = [family.BitVector[n] for n in (64, 96, 24)]

        class Switch(Peak):
            def __call__(self, pool: Pool, code: Code) -> Tracks:
                result = []
                for i, sources in enumerate(choices):
                    width = len(sources).bit_length()
                    values = [Bit(0)] + [pool[k] for k in sources]
                    result.append(select(values, code[4 * i : 4 * i + width]))
                return Tracks(result + [Bit(0)] * (24 - len(result)))

        return Switch

    return switch

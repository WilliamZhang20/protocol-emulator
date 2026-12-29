"""Bank-local DMA ports. Bytes stop at SRAM. The array exchanges bits."""

from peak import Peak, family_closure

from architecture.primitives.mux import select


@family_closure
def descriptor(family):
    Bit = family.Bit
    Addr, Wide, Result = [family.BitVector[n] for n in (11, 12, 4)]

    class Descriptor(Peak):
        def __call__(
            self,
            rst_n: Bit,
            bank: Bit,
            start: Bit,
            base: Addr,
            length: Addr,
            active: Bit,
            error: Bit,
            finished: Bit,
        ) -> Result:
            end = Wide(list(base[:10]) + [Bit(0)] * 2) + Wide(list(length) + [Bit(0)])
            invalid = (bank ^ base[10]) | (length == 0) | end.bvugt(Wide(1024))
            begin = start & ~active
            launch = begin & ~invalid
            return Result(
                [
                    rst_n & launch,
                    rst_n & (launch | (active & ~finished)),
                    rst_n & ((begin & invalid) | (active & finished)),
                    rst_n & begin.ite(invalid, error),
                ]
            )

    return Descriptor


@family_closure
def route(family):
    """Independent TX clock, RX clock and RX data selected at each boundary."""
    Bit = family.Bit
    Pool, Code, Result = [family.BitVector[n] for n in (14, 12, 3)]

    class Route(Peak):
        def __call__(self, pool: Pool, code: Code) -> Result:
            inputs = [Bit(0), Bit(1)] + list(pool)
            return Result([select(inputs, code[4 * i : 4 * i + 4]) for i in range(3)])

    return Route


@family_closure
def row(family):
    """Select a single local return. Reject off-column and disabled bindings."""
    Bit = family.Bit
    Site, Signals, Result = [family.BitVector[n] for n in (4, 9, 6)]

    class Row(Peak):
        def __call__(self, east: Bit, site: Site, signals: Signals) -> Result:
            selected = [site == east.ite(Site(4 + 4 * i), Site(1 + 4 * i)) for i in range(3)]
            ports = [
                selected[i].ite(signals[i * 3 : i * 3 + 3], family.BitVector[3](0))
                for i in range(3)
            ]
            return Result(list(ports[0] | ports[1] | ports[2]) + selected)

    return Row


@family_closure
def transmit(family):
    """The DMA FIFO holds the byte until its last accepted bit."""
    Bit = family.Bit
    Index, Width, Byte, Result = [family.BitVector[n] for n in (3, 4, 8, 6)]

    class Transmit(Peak):
        def __call__(
            self,
            enabled: Bit,
            run: Bit,
            start: Bit,
            valid: Bit,
            advance: Bit,
            data: Byte,
            width: Width,
            pos: Index,
        ) -> Result:
            live = enabled & run & ~start & valid
            fire = live & advance
            last = (pos == 7) | (Width(list(pos) + [Bit(0)]) + Width(1) == width)
            next_pos = (enabled & ~start & ~(fire & last)).ite(
                pos + fire.ite(Index(1), Index(0)), Index(0)
            )
            return Result(
                list(next_pos) + [fire & last, live & select(list(data)[::-1], pos), live]
            )

    return Transmit


@family_closure
def receive(family):
    """The eighth accepted bit seals the byte. Hold it through downstream stalls."""
    Bit = family.Bit
    Index, Byte, Result = [family.BitVector[n] for n in (3, 8, 13)]

    class Receive(Peak):
        def __call__(
            self,
            enabled: Bit,
            run: Bit,
            start: Bit,
            advance: Bit,
            data: Bit,
            ready: Bit,
            pos: Index,
            partial: Byte,
            full: Bit,
        ) -> Result:
            keep = enabled & ~start
            room = keep & run & (~full | ready)
            fire = room & advance
            count = fire.ite(pos + Index(1), pos)
            word = fire.ite(Byte([data] + list(partial[:7])), partial)
            pending = (full & ~ready) | (fire & (pos == 7))
            return Result(
                list(keep.ite(count, Index(0)))
                + list(keep.ite(word, Byte(0)))
                + [keep & pending, room]
            )

    return Receive


@family_closure
def expose(family):
    """Terminate only on the selected row of this bank."""
    Bit = family.Bit
    Mask, Result = family.BitVector[3], family.BitVector[12]

    class Expose(Peak):
        def __call__(
            self,
            rows: Mask,
            data: Bit,
            valid: Bit,
            last: Bit,
            writes: Mask,
            room: Bit,
            pages: Mask,
            other_room: Bit,
        ) -> Result:
            out = []
            for i in range(3):
                out.extend(
                    [
                        rows[i] & data,
                        rows[i] & valid,
                        rows[i] & valid & last,
                        (writes[i] & room) | (pages[i] & other_room),
                    ]
                )
            return Result(out)

    return Expose


@family_closure
def feed(family):
    Bit = family.Bit
    Byte, Width, Result = [family.BitVector[n] for n in (8, 4, 13)]

    class Feed(Peak):
        def __call__(
            self,
            valid: Bit,
            payload: Byte,
            packed_mode: Bit,
            suffix: Bit,
            extra: Byte,
            width: Width,
        ) -> Result:
            return Result(
                list(suffix.ite(extra, payload))
                + list(packed_mode.ite(width, Width(8)))
                + [suffix | (valid & ~packed_mode)]
            )

    return Feed


@family_closure
def rx_error(family):
    Bit = family.Bit
    Mask = family.BitVector[3]

    class Error(Peak):
        def __call__(self, selected: Mask, fault: Mask, transfer: Bit) -> Bit:
            return transfer & ((selected & fault) != 0)

    return Error


MODELS = {
    "local_rx_error": rx_error,
    "local_descriptor": descriptor,
    "local_route": route,
    "local_row": row,
    "local_transmit": transmit,
    "local_receive": receive,
    "local_expose": expose,
    "local_feed": feed,
}


@family_closure
def edge_return(family):
    """Select one row of an outer column using the one-based endpoint ABI."""
    Bit = family.Bit
    Site, Port = family.BitVector[4], family.BitVector[9]

    class EdgeReturn(Peak):
        def __call__(self, east: Bit, site: Site, middle: Port,
                     bottom: Port) -> Port:
            zero = Port(0)
            b = site == east.ite(Site(8), Site(5))
            c = site == east.ite(Site(12), Site(9))
            return b.ite(middle, zero) | c.ite(bottom, zero)
    return EdgeReturn

"""One registered command path per two-column island, one hop per row."""
from peak import Peak, family_closure


@family_closure
def inject(family):
    Bit = family.Bit
    Address, Byte, Link, Packet = [family.BitVector[n] for n in (11, 8, 16, 19)]

    class Inject(Peak):
        def __call__(self, east: Bit, boot: Bit, addr: Address, data: Byte,
                     link: Link) -> Packet:
            # LSB first: data, byte, column within island, row, switch, valid.
            local = boot & addr.bvult(Address(768)) & (addr[7] == east)
            initial = Packet(list(data) + list(addr[:7]) + list(addr[8:10]) + [Bit(0), local])
            # Switch storage follows the PE region, seven bytes per site.
            routes = addr.bvuge(Address(768)) & addr.bvult(Address(852))
            middle = addr.bvuge(Address(796))
            bottom = addr.bvuge(Address(824))
            right = bottom.ite(addr.bvuge(Address(838)),
                               middle.ite(addr.bvuge(Address(810)), addr.bvuge(Address(782))))
            switch = Packet(list(data) + list(addr[:7]) +
                            [middle & ~bottom, bottom, Bit(1), boot & (right == east)])
            live = Packet(list(link[:12]) + [Bit(0), Bit(0)] + list(link[12:15]) + [Bit(0), link[15]])
            return link[15].ite(live, routes.ite(switch, initial))
    return Inject


@family_closure
def row_hop(family):
    Bit = family.Bit
    Row, Packet, Result = [family.BitVector[n] for n in (2, 19, 21)]

    class RowHop(Peak):
        def __call__(self, reset_n: Bit, row: Row, incoming: Packet, held: Packet) -> Result:
            receive = reset_n & incoming[18]
            payload = receive.ite(incoming, held)
            here = Row(held[15:17]) == row
            valid = reset_n & held[18]
            return Result(list(payload[:18]) + [receive, valid & ~here, valid & here])
    return RowHop


@family_closure
def row_tap(family):
    Bit = family.Bit
    Row, Payload, Result = [family.BitVector[n] for n in (2, 18, 15)]

    class RowTap(Peak):
        def __call__(self, row: Row, side: Bit, held: Payload, fire: Bit) -> Result:
            local = ~held[17] & (held[14] == side) & (Row(held[15:17]) == row)
            data = [local & bit for bit in held[:14]]
            return Result(data + [local & fire])
    return RowTap


@family_closure
def switch_tap(family):
    Bit = family.Bit
    Payload, Result = family.BitVector[18], family.BitVector[16]

    class SwitchTap(Peak):
        def __call__(self, held: Payload, fire: Bit) -> Result:
            return Result([held[17] & bit for bit in held[:15]] + [held[17] & fire])
    return SwitchTap


@family_closure
def row_return(family):
    Row, Site, Status = [family.BitVector[n] for n in (2, 3, 4)]

    class RowReturn(Peak):
        def __call__(self, row: Row, site: Site, left: Status, right: Status,
                     below: Status) -> Status:
            return (Row(site[1:]) == row).ite(site[0].ite(right, left), below)
    return RowReturn

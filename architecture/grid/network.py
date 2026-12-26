"""Combinational boundary between registered producers and PE input muxes."""
from peak import Peak, family_closure

from architecture import fabric as grid
from architecture.grid.datapath import datapath
from architecture.peak_mux import select


@family_closure
def network(family):
    BV = family.BitVector
    zero = family.Bit(0)
    Taps, Events, Extras = BV[60], BV[3], BV[45]
    Switches, Inserts, Links = BV[632], BV[480], BV[210]
    route = datapath(family)()

    class Network(Peak):
        def __call__(self, taps: Taps, events: Events, extras: Extras,
                     switches: Switches, inserts: Inserts) -> Links:
            # Horizontal passes precede vertical passes. Within a pass each
            # straight predecessor has already been evaluated.
            links = [zero] * 210

            def arrivals(p, d):
                if not grid.linked(p, d ^ 1):
                    return list(events) if d == 0 else [zero] * len(grid.LANES[d])
                prev = p - grid.STEP[d]
                return [links[14*prev+s] for s in grid.LANES[d]]

            for d, lanes in enumerate(grid.LANES):
                for p in sorted(grid.POSITION, reverse=grid.STEP[d] < 0):
                    if not grid.linked(p, d):
                        continue
                    cell = grid.OWNER[p]
                    local = taps[4*cell:4*cell+4]
                    forward = arrivals(p, d)
                    if d >= 2:
                        forward = arrivals(p, 0) + arrivals(p, 1) + forward
                    else:
                        forward += [zero] * 7
                    for s in lanes:
                        off = 8*(grid.BASE[p]-grid.BASE[0]) + 4*grid.active(p).index(s)
                        code = switches[off:off+4] & BV[4](7 if d < 2 else 15)
                        bit = route(local, BV[10](forward), code)
                        if grid.injection_mask(p) & (3 << (2*s)):
                            i = 32*cell + 2*s
                            bit = select([bit, *extras[3*p:3*p+3]], inserts[i:i+2])
                        links[14*p+s] = bit
            return Links(links)
    return Network

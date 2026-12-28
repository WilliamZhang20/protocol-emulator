"""One ordered writer shared between host commands and autonomous SRAM reads."""
from peak import Peak, family_closure


@family_closure
def page_request(family):
    Bit = family.Bit
    Index, Slot, Result = family.BitVector[3], family.BitVector[8], family.BitVector[12]

    class PageRequest(Peak):
        def __call__(self, running: Bit, enabled: Bit, full: Bit, autofill: Bit,
                     waiting: Bit, user: Bit, busy: Bit, slot: Slot, index: Index) -> Result:
            issue = running & enabled & autofill & ~full & ~waiting & ~user & ~busy
            return Result(list(index) + list(slot) + [issue])
    return PageRequest


@family_closure
def page_writer(family):
    Bit = family.Bit
    Index, Site, Byte, Result = [family.BitVector[n] for n in (3, 4, 8, 55)]

    class PageWriter(Peak):
        def __call__(self, rst_n: Bit, running: Bit, write: Bit, offset: Byte, data: Byte,
                     status: Site, site: Site, index: Index, slot: Byte, limit: Byte,
                     autofill: Bit, waiting: Bit, fault: Bit, armed: Bit,
                     grant: Bit, response: Bit, payload: Byte) -> Result:
            live = rst_n & running
            enabled, owner, full, parked = status
            select = write & (offset == 0x60)
            direct = write & offset.bvuge(Byte(0x61)) & offset.bvule(Byte(0x65))
            base = write & (offset == 0x66)
            start = write & (offset == 0x67)
            ordered = offset == (Byte(0x61) + Byte(list(index) + [Bit(0)]*5))
            available = armed & enabled & ~full & ~fault
            manual = direct & ~autofill & ordered & available
            # SRAM addresses are eight-byte records. The high slot bit
            # selects the bank. A run never straddles the island boundary.
            begin = (start & ~waiting & ~autofill & armed & enabled & ~fault &
                     (index == 0) & slot.bvule(data) & (slot[7] == data[7]) & (slot[7] == site[1]))
            bad = (direct & ~manual) | (start & ~begin) | (base & (autofill | (index != 0)))
            store = live & ~select & ~bad & (manual | (autofill & waiting & response & available))
            last = store & (index == 4)
            advance = last & autofill
            addr = (Site(list(index)+[Bit(0)]) + owner.ite(Site(0), Site(5)))
            value = autofill.ite(payload, data)
            # Selecting a site aborts an incomplete page. Drain a granted read
            # before reusing its port. No response from that read can publish.
            next_wait = rst_n & (grant | (waiting & ~response))
            next_site = rst_n.ite(select.ite(Site(data[:4]), site), Site(0))
            next_index = (select | last | ~live).ite(Index(0), index + Index([store, Bit(0), Bit(0)]))
            next_slot = (base & ~autofill).ite(data, advance.ite(slot + Byte(1), slot))
            # A fresh selection must supply its own base before START.
            # An opposite-bank sentinel cannot pass the local-range check.
            next_slot = select.ite(Byte([Bit(0)]*7 + [~data[1]]), next_slot)
            next_limit = begin.ite(data, limit)
            auto = live & ~select & ~bad & (begin | (autofill & ~(advance & (slot == limit))))
            error = live & ~select & (fault | bad)
            ready = live & (select | (armed & ~(last & (~autofill | (slot == limit)))))
            info = Byte([enabled, owner, full, parked, autofill, waiting, fault, armed])
            return Result(list(next_site) + list(next_index) + list(next_slot) + list(next_limit) +
                          [auto, next_wait, error, ready] + list(info) + list(addr) +
                          [Bit(0), Bit(0)] + list(site) + [Bit(1)] + list(value) + [store])
    return PageWriter


@family_closure
def page_session(family):
    """Stopping a modified store invalidates the boot page until a reload."""
    Bit = family.Bit
    Result = family.BitVector[2]

    class PageSession(Peak):
        def __call__(self, rst_n: Bit, clear: Bit, run: Bit, held: Bit,
                     changed: Bit, dirty: Bit, stale: Bit) -> Result:
            keep = rst_n & ~clear
            return Result([keep & (dirty | changed), keep & (stale | (dirty & (~run | held)))])
    return PageSession

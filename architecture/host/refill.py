"""Two island cursors share one SRAM return and independent row links."""
from peak import Peak, family_closure


@family_closure
def page_port(family):
    """A grant reserves the return port. Rotate priority only on acceptance."""
    Bit = family.Bit
    Byte, Result = family.BitVector[8], family.BitVector[7]

    class PagePort(Peak):
        def __call__(self, rst_n: Bit, write: Bit, offset: Byte, east: Bit,
                     focus: Bit, turn: Bit, west_req: Bit, east_req: Bit,
                     waiting: Bit, user: Bit, busy: Bit, ready: Bit) -> Result:
            select = write & (offset == 0x60)
            change = select | (write & (offset == 0x69))
            bank = change.ite(east, focus)
            command = write & (offset != 0x69)
            take_east = east_req & (~west_req | turn)
            issue = rst_n & (west_req | east_req) & ~(waiting | user | busy | write)
            grant = issue & ready
            return Result([rst_n & bank, rst_n & grant.ite(~take_east, turn),
                           command & ~bank, command & bank, issue, take_east, grant])
    return PagePort


@family_closure
def page_request(family):
    Bit = family.Bit
    Index, Slot, Addr, Result = [family.BitVector[n] for n in (3, 8, 10, 12)]

    class PageRequest(Peak):
        def __call__(self, running: Bit, enabled: Bit, full: Bit, autofill: Bit,
                     slot: Slot, index: Index, dense: Bit, east: Bit) -> Result:
            # Compact slots occupy bytes 4..1023. Legacy slots include a bank bit.
            local = Addr(list(slot) + [Bit(0)]*2)
            scaled = Addr([Bit(0)]*2 + list(slot))
            offset = Addr(list(index) + [Bit(0)]*7)
            compact = scaled + local + Addr(4) + offset
            legacy = Addr(list(index) + list(slot[:7]))
            issue = running & enabled & autofill & ~full
            return Result(list(dense.ite(compact, legacy)) + [east, issue])
    return PageRequest


@family_closure
def page_range(family):
    """Repeat an even prefix so the linked PC half stays correct after wrap."""
    Bit = family.Bit
    Byte, Result = family.BitVector[8], family.BitVector[46]

    class PageRange(Peak):
        def __call__(self, select: Bit, write: Bit, offset: Byte, data: Byte,
                     east: Bit, idle: Bit, advance: Bit, slot: Byte, limit: Byte,
                     first: Byte, stop: Byte, repeats: Byte, dense: Bit, based: Bit, bounded: Bit) -> Result:
            base = write & (offset == 0x66)
            count = write & (offset == 0x68)
            boundary = write & (offset == 0x6b)
            compact = offset == 0x6a
            start = write & ((offset == 0x67) | compact)
            local = (slot[7] == east) & (data[7] == east)
            legal = based & slot.bvule(data) & compact.ite(data.bvult(Byte(204)), local)
            loop = repeats != 0
            even = first[0] ^ stop[0]
            valid = ~loop | (bounded & first.bvule(stop) & stop.bvule(data) & even)
            begin = start & idle & legal & valid
            bad = (start & ~begin) | ((base | count | boundary) & ~idle)
            wrap = advance & loop & (slot == stop)
            done = advance & ~wrap & (slot == limit)
            cursor = wrap.ite(first, advance.ite(slot + Byte(1), slot))
            left = wrap.ite(repeats - Byte(1), repeats)
            return Result(list(base.ite(data, cursor)) + list(begin.ite(data, limit)) +
                          list(base.ite(data, first)) + list(boundary.ite(data, stop)) +
                          list(select.ite(Byte(0), count.ite(data, left))) +
                          [begin.ite(compact, dense), ~select & (based | base),
                           ~select & (bounded | boundary), begin, bad, done])
    return PageRange


@family_closure
def page_writer(family):
    """Only a fifth accepted byte publishes a page. Abort drains a pending read."""
    Bit = family.Bit
    Index, Site, Byte, Result = [family.BitVector[n] for n in (3, 4, 8, 41)]

    class PageWriter(Peak):
        def __call__(self, rst_n: Bit, running: Bit, write: Bit, offset: Byte, data: Byte,
                     status: Site, site: Site, index: Index, autofill: Bit, waiting: Bit,
                     fault: Bit, armed: Bit, grant: Bit, response: Bit, payload: Byte,
                     start_read: Bit, bad_range: Bit, done: Bit) -> Result:
            live = rst_n & running
            enabled, owner, full, parked = status
            select = write & (offset == 0x60)
            direct = write & offset.bvuge(Byte(0x61)) & offset.bvule(Byte(0x65))
            ordered = offset == (Byte(0x61) + Byte(list(index) + [Bit(0)]*5))
            available = armed & enabled & ~full & ~fault
            manual = direct & ~autofill & ordered & available
            bad = (direct & ~manual) | bad_range
            returned = autofill & waiting & response & available
            store = live & ~select & ~bad & (manual | returned)
            last = store & (index == 4)
            addr = Site(list(index) + [Bit(0)]) + owner.ite(Site(0), Site(5))
            value = autofill.ite(payload, data)
            next_wait = rst_n & (grant | (waiting & ~response))
            next_site = rst_n.ite(select.ite(Site(data[:4]), site), Site(0))
            step = store.ite(index + Index(1), index)
            next_index = (select | last | ~live).ite(Index(0), step)
            auto = live & ~select & ~bad & (start_read | (autofill & ~done))
            error = live & ~select & (fault | bad)
            ready = live & (select | (armed & ~(done | (last & ~autofill))))
            info = Byte([enabled, owner, full, parked, autofill, waiting, fault, armed])
            idle = live & armed & enabled & ~fault & ~autofill & ~waiting & (index == 0)
            return Result(list(next_site) + list(next_index) + [auto, next_wait, error, ready] +
                          list(info) + list(addr) + [Bit(0), Bit(0)] + list(site) + [Bit(1)] +
                          list(value) + [store, last & autofill, idle])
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


@family_closure
def delivery(family):
    """The far row closes at +4. Its status reaches the cursor two edges later."""
    Bit = family.Bit
    Pipe, Result = family.BitVector[9], family.BitVector[11]

    class Delivery(Peak):
        def __call__(self, running: Bit, store: Bit, last_byte: Bit, pipe: Pipe) -> Result:
            accepted = store & running
            first = [accepted] + [running & b for b in pipe[:2]]
            tail = [accepted & last_byte] + [running & b for b in pipe[3:8]]
            # Keep the three-cycle writer spacing. A final byte also drains
            # the status path before the same reader may issue again.
            return Result(first + tail + [pipe[:3] != 0, pipe[3:] != 0])
    return Delivery

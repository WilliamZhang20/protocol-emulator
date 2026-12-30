"""Two island cursors share one SRAM return and independent row links."""
from peak import Peak, family_closure

from architecture.primitives.registers import register


@family_closure
def page_issue(family):
    """Select the SRAM request without any path from the ready signal."""
    Bit, Request = family.Bit, family.BitVector[2]

    class PageIssue(Peak):
        def __call__(self, rst_n: Bit, write: Bit, turn: Bit, owed: Bit, west_req: Bit,
                     east_req: Bit, waiting: Bit, user: Bit, busy: Bit) -> Request:
            east = east_req & (~west_req | turn)
            issue = rst_n & (west_req | east_req) & ~(waiting | (user & ~owed) | busy | write)
            return Request([issue, east])
    return PageIssue


@family_closure
def refill_port(family):
    """Reserve the return port and rotate priority only on acceptance."""
    Bit = family.Bit
    State, Byte, Pins = [family.BitVector[n] for n in (3, 8, 5)]

    class RefillPort(Peak):
        def __init__(self, current=None):
            self.state = register(family, State, current)
            self.issue = page_issue(family)()

        def __call__(self, rst_n: Bit, write: Bit, offset: Byte, east: Bit,
                     west_req: Bit, east_req: Bit, waiting: Bit, user: Bit,
                     busy: Bit, ready: Bit) -> Pins:
            request, pick = self.issue(rst_n, write, self.state[1], self.state[2], west_req,
                                       east_req, waiting, user, busy)
            west, east_write, grant = self.commit(
                rst_n, write, offset, east, request, pick, ready, west_req | east_req,
                user, waiting)
            return Pins([west, east_write, request, pick, grant])

        def commit(self, rst_n, write, offset, east, issue, take_east, ready, demand,
                   user, waiting):
            focus, turn, owed = self.state
            select = write & (offset == 0x60)
            change = select | (write & (offset == 0x69))
            bank = change.ite(east, focus)
            command = write & (offset != 0x69)
            grant = issue & ready
            # After a contested host transfer, hold priority until a refill wins.
            host_grant = user & ~waiting & ~issue & ready
            reserve = demand & ~grant & (owed | host_grant)
            self.state = State([rst_n & bank, rst_n & grant.ite(~take_east, turn),
                                rst_n & reserve])
            return command & ~bank, command & bank, grant
    return RefillPort


@family_closure
def page_request(family):
    """Keep each island's request independent of the shared address adder."""
    Bit = family.Bit

    class PageRequest(Peak):
        def __call__(self, running: Bit, enabled: Bit, full: Bit, autofill: Bit) -> Bit:
            return running & enabled & autofill & ~full
    return PageRequest


@family_closure
def page_address(family):
    """The single SRAM port translates only the selected cursor."""
    Bit = family.Bit
    Cursor, Addr, Result = [family.BitVector[n] for n in (13, 10, 11)]

    class PageAddress(Peak):
        def __call__(self, pick_east: Bit, west: Cursor, east: Cursor) -> Result:
            cursor = pick_east.ite(east, west)
            slot, index, dense, bank = cursor[:8], cursor[8:11], cursor[11], cursor[12]
            # Compact slots occupy bytes 4..1023. Legacy slots include a bank bit.
            local = Addr(list(slot) + [Bit(0)]*2)
            scaled = Addr([Bit(0)]*2 + list(slot))
            offset = Addr(list(index) + [Bit(0)]*7)
            compact = scaled + local + Addr(4) + offset
            legacy = Addr(list(index) + list(slot[:7]))
            return Result(list(dense.ite(compact, legacy)) + [bank])
    return PageAddress


@family_closure
def page_cursor(family):
    """Repeat an even prefix so the linked PC half stays correct after wrap."""
    Bit = family.Bit
    Byte, State, Pins = [family.BitVector[n] for n in (8, 43, 3)]

    class PageCursor(Peak):
        def __init__(self, current=None):
            self.state = register(family, State, current)

        def __call__(self, select: Bit, write: Bit, offset: Byte, data: Byte,
                     east: Bit, idle: Bit, advance: Bit) -> Pins:
            q = self.state
            slot, limit, first, stop, repeats = (q[i:i+8] for i in range(0, 40, 8))
            dense, based, bounded = q[40:]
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
            self.state = State(list(base.ite(data, cursor)) + list(begin.ite(data, limit)) +
                          list(base.ite(data, first)) + list(boundary.ite(data, stop)) +
                          list(select.ite(Byte(0), count.ite(data, left))) +
                          [begin.ite(compact, dense), ~select & (based | base),
                           ~select & (bounded | boundary)])
            return Pins([begin, bad, done])
    return PageCursor


@family_closure
def refill_writer(family):
    """Only a fifth accepted byte publishes a page. Abort drains a pending read."""
    Bit = family.Bit
    Index, Site, Byte, State, Pins = [family.BitVector[n] for n in (3, 4, 8, 11, 30)]

    class RefillWriter(Peak):
        def __init__(self, current=None):
            self.state = register(family, State, current)

        def __call__(self, rst_n: Bit, running: Bit, write: Bit, offset: Byte, data: Byte,
                     status: Site, grant: Bit, response: Bit, payload: Byte,
                     start_read: Bit, bad_range: Bit, done: Bit) -> Pins:
            site, index = self.state[:4], self.state[4:7]
            autofill, waiting, fault, armed = self.state[7:]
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
            self.state = State(list(next_site) + list(next_index) + [auto, next_wait, error, ready])
            return Pins(list(info) + list(addr) + [Bit(0), Bit(0)] + list(site) + [Bit(1)] +
                          list(value) + [store, last & autofill, idle])
    return RefillWriter


@family_closure
def return_pipeline(family):
    """The far row closes at +4. Its status reaches the cursor two edges later."""
    Bit = family.Bit
    Pipe, Pins = family.BitVector[5], family.BitVector[2]

    class ReturnPipeline(Peak):
        def __init__(self, current=None):
            self.state = register(family, Pipe, current)

        def __call__(self, running: Bit, store: Bit, last_byte: Bit) -> Pins:
            pipe = self.state

            def cooldown(count, restart, length):
                Ticks = family.BitVector[len(count)]
                left = (count != 0).ite(count - Ticks(1), Ticks(0))
                return running.ite(restart.ite(Ticks(length), left), Ticks(0))

            # Only the most recent write to each guard sets its release edge.
            stage = cooldown(pipe[:2], store, 3)
            drain = cooldown(pipe[2:], store & last_byte, 6)
            self.state = stage.concat(drain)
            return Pins([pipe[:2] != 0, pipe[2:] != 0])
    return ReturnPipeline


@family_closure
def refill_session(family):
    """Stopping a modified store invalidates the boot page until a reload."""
    Bit, State = family.Bit, family.BitVector[2]

    class RefillSession(Peak):
        def __init__(self, current=None):
            self.state = register(family, State, current)

        def __call__(self, rst_n: Bit, clear: Bit, run: Bit, held: Bit, changed: Bit) -> State:
            q = self.state
            dirty, stale = q
            keep = rst_n & ~clear
            self.state = State([keep & (dirty | changed), keep & (stale | (dirty & (~run | held)))])
            return q
    return RefillSession


# Register boundaries for Magma and arbitrary-state proofs.
@family_closure
def page_port(family):
    Bit = family.Bit
    State, Byte, Result = [family.BitVector[n] for n in (3, 8, 6)]
    Port = refill_port(family)

    class PagePort(Peak):
        def __call__(self, rst_n: Bit, write: Bit, offset: Byte, east: Bit,
                     focus: Bit, turn: Bit, owed: Bit, issue: Bit, pick: Bit, ready: Bit,
                     demand: Bit, user: Bit, waiting: Bit) -> Result:
            port = Port(State([focus, turn, owed]))
            pins = port.commit(rst_n, write, offset, east, issue, pick, ready,
                               demand, user, waiting)
            return Result(list(port.state) + list(pins))
    return PagePort


@family_closure
def page_range(family):
    Bit = family.Bit
    Byte, State, Result = [family.BitVector[n] for n in (8, 43, 46)]
    Cursor = page_cursor(family)

    class PageRange(Peak):
        def __call__(self, select: Bit, write: Bit, offset: Byte, data: Byte,
                     east: Bit, idle: Bit, advance: Bit, slot: Byte, limit: Byte,
                     first: Byte, stop: Byte, repeats: Byte, dense: Bit, based: Bit, bounded: Bit) -> Result:
            current = slot.concat(limit).concat(first).concat(stop).concat(repeats)
            unit = Cursor(State(list(current) + [dense, based, bounded]))
            pins = unit(select, write, offset, data, east, idle, advance)
            return unit.state.concat(pins)
    return PageRange


@family_closure
def page_writer(family):
    Bit = family.Bit
    Index, Site, Byte, State, Result = [family.BitVector[n] for n in (3, 4, 8, 11, 41)]
    Writer = refill_writer(family)

    class PageWriter(Peak):
        def __call__(self, rst_n: Bit, running: Bit, write: Bit, offset: Byte, data: Byte,
                     status: Site, site: Site, index: Index, autofill: Bit, waiting: Bit,
                     fault: Bit, armed: Bit, grant: Bit, response: Bit, payload: Byte,
                     start_read: Bit, bad_range: Bit, done: Bit) -> Result:
            unit = Writer(State(list(site) + list(index) + [autofill, waiting, fault, armed]))
            pins = unit(rst_n, running, write, offset, data, status, grant, response,
                        payload, start_read, bad_range, done)
            return unit.state.concat(pins)
    return PageWriter


@family_closure
def delivery(family):
    Bit = family.Bit
    Pipe, Result = family.BitVector[5], family.BitVector[7]
    Pipeline = return_pipeline(family)

    class Delivery(Peak):
        def __call__(self, running: Bit, store: Bit, last_byte: Bit, pipe: Pipe) -> Result:
            unit = Pipeline(pipe)
            pins = unit(running, store, last_byte)
            return unit.state.concat(pins)
    return Delivery


@family_closure
def page_session(family):
    Bit, State = family.Bit, family.BitVector[2]
    Session = refill_session(family)

    class PageSession(Peak):
        def __call__(self, rst_n: Bit, clear: Bit, run: Bit, held: Bit,
                     changed: Bit, dirty: Bit, stale: Bit) -> State:
            unit = Session(State([dirty, stale]))
            unit(rst_n, clear, run, held, changed)
            return unit.state
    return PageSession

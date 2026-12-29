"""Two-bank descriptor issue, retirement and endpoint accounting."""
from peak import Peak, family_closure

from architecture.primitives.registers import register


@family_closure
def bank_reservation(family):
    Bit = family.Bit
    State, Pins = family.BitVector[3], family.BitVector[4]

    class BankReservation(Peak):
        def __init__(self, current=None):
            self.state = register(family, State, current)

        def __call__(self, rst_n: Bit, island: Bit, first: Bit,
                     second: Bit, finished: Bit) -> Pins:
            occupied, owner, prefer = self.state
            choose = second & (~first | prefer)
            launch = ~occupied & (first | second)
            busy = rst_n & (launch | (occupied & ~finished))
            who = rst_n & launch.ite(choose, owner)
            priority_next = rst_n.ite(launch.ite(~choose, prefer), island)
            self.state = State([busy, who, priority_next])
            return Pins([choose, launch, occupied & ~owner, occupied & owner])
    return BankReservation


@family_closure
def segment_cursor(family):
    Bit = family.Bit
    Addr, Wide, State = [family.BitVector[n] for n in (11, 12, 25)]

    class SegmentCursor(Peak):
        def __init__(self, current=None):
            self.state = register(family, State, current)

        def __call__(self, rst_n: Bit, start: Bit, origin: Addr, count: Addr, retired: Bit) -> Addr:
            q = self.state
            active, error, cursor, remaining = q[0], q[2], q[3:14], q[14:25]
            room = Addr(1024) - Addr(list(cursor[:10]) + [Bit(0)])
            chunk = remaining.bvult(room).ite(remaining, room)
            end = Wide(list(origin)+[Bit(0)]) + Wide(list(count)+[Bit(0)])
            invalid = (count == 0) | end.bvugt(Wide(2048))
            begin = start & ~active
            final = retired & (chunk == remaining)
            cross = ~begin & retired & ~final
            accept = begin & ~invalid
            busy = rst_n & (accept | (active & ~final))
            done = rst_n & begin.ite(invalid, final)
            failed = rst_n & begin.ite(invalid, error)
            pos = accept.ite(origin, cross.ite(Addr(1024), cursor))
            left = accept.ite(count, cross.ite(remaining - chunk, remaining))
            self.state = State([busy, done, failed] + list(rst_n.ite(pos, Addr(0))) +
                               list(rst_n.ite(left, Addr(0))))
            return chunk
    return SegmentCursor


@family_closure
def accounting(family):
    Bit = family.Bit
    Count = family.BitVector[11]
    Result = family.BitVector[22]

    class Accounting(Peak):
        def __call__(self, rst_n: Bit, read_start: Bit, write_start: Bit,
                     length: Count, take: Bit, store: Bit, left: Count, written: Count) -> Result:
            remaining = read_start.ite(length, take.ite(left - Count(1), left))
            committed = store.ite(written + Count(1), written)
            return Result(list(rst_n.ite(remaining, Count(0))) +
                          list((rst_n & ~write_start).ite(committed, Count(0))))
    return Accounting


# Register boundaries for Magma and arbitrary-state proofs.
@family_closure
def arbitrate(family):
    Bit = family.Bit
    State, Result = family.BitVector[3], family.BitVector[7]
    Bank = bank_reservation(family)

    class Arbitrate(Peak):
        def __call__(self, rst_n: Bit, island: Bit, first: Bit, second: Bit,
                     occupied: Bit, owner: Bit, prefer: Bit, finished: Bit) -> Result:
            unit = Bank(State([occupied, owner, prefer]))
            pins = unit(rst_n, island, first, second, finished)
            return pins.concat(unit.state)
    return Arbitrate


@family_closure
def segment(family):
    Bit = family.Bit
    Addr = family.BitVector[11]
    State = family.BitVector[25]
    Cursor = segment_cursor(family)
    Result = family.BitVector[36]

    class Segment(Peak):
        def __call__(self, rst_n: Bit, start: Bit, origin: Addr, count: Addr,
                     active: Bit, error: Bit, cursor: Addr, remaining: Addr,
                     retired: Bit) -> Result:
            # Done is a pulse. Its old value never feeds the next decision.
            unit = Cursor(State([active, Bit(0), error] + list(cursor) + list(remaining)))
            chunk = unit(rst_n, start, origin, count, retired)
            return chunk.concat(unit.state)
    return Segment

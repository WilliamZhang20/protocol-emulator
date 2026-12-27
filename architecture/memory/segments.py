"""Two-bank descriptor issue, retirement and endpoint accounting."""
from peak import Peak, family_closure


@family_closure
def arbitrate(family):
    Bit = family.Bit
    Result = family.BitVector[7]

    class Arbitrate(Peak):
        def __call__(self, rst_n: Bit, island: Bit, first: Bit, second: Bit,
                     occupied: Bit, owner: Bit, prefer: Bit, finished: Bit) -> Result:
            choose = second & (~first | prefer)
            launch = ~occupied & (first | second)
            busy = rst_n & (launch | (occupied & ~finished))
            who = rst_n & launch.ite(choose, owner)
            priority_next = rst_n.ite(launch.ite(~choose, prefer), island)
            return Result([choose, launch, occupied & ~owner, occupied & owner,
                           busy, who, priority_next])
    return Arbitrate


@family_closure
def segment(family):
    Bit = family.Bit
    Addr = family.BitVector[11]
    Wide = family.BitVector[12]
    Result = family.BitVector[36]

    class Segment(Peak):
        def __call__(self, rst_n: Bit, start: Bit, origin: Addr, count: Addr,
                     active: Bit, error: Bit, cursor: Addr, remaining: Addr,
                     retired: Bit) -> Result:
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
            return Result(list(chunk) + [busy, done, failed] +
                          list(rst_n.ite(pos, Addr(0))) + list(rst_n.ite(left, Addr(0))))
    return Segment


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

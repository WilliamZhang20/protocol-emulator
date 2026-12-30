"""Bank-facing transfer and FIFO control, shared by both fabrics."""
from peak import Peak, family_closure

from architecture.primitives.registers import Layout


TRANSFER = Layout("TransferState", address=11, remaining=11, active=1, done=1, error=1)


@family_closure
def transfer(family):
    Bit = family.Bit
    Addr, Wide, Result = [family.BitVector[n] for n in (11, 12, TRANSFER.width + 1)]

    class Transfer(Peak):
        def __call__(self, rst_n: Bit, enable: Bit, start: Bit, base: Addr, length: Addr,
                     active: Bit, error: Bit, address: Addr, remaining: Addr,
                     empty: Bit, outstanding: Bit, reserve: Bit, issue: Bit) -> Result:
            enabled = rst_n & enable
            begin = start & ~active
            end = Wide(list(base) + [Bit(0)]) + Wide(list(length) + [Bit(0)])
            invalid = outstanding | (length == 0) | end.bvugt(Wide(2048))
            accept = begin & ~invalid
            finish = active & (remaining == 0) & empty & ~outstanding
            busy = (active & ~finish) | accept
            done = finish | (begin & invalid)
            pos = issue.ite(address + Addr(1), accept.ite(base, address))
            left = reserve.ite(remaining - Addr(1), accept.ite(length, remaining))
            fields = TRANSFER.pack(address=pos, remaining=left, active=busy, done=done,
                                   error=begin.ite(invalid, error))
            normal = Result(fields + [begin])
            return enabled.ite(normal, Result(0))
    return Transfer


@family_closure
def page(family):
    Bit = family.Bit
    Result = family.BitVector[4]

    class Page(Peak):
        def __call__(self, run: Bit, ready: Bit, valid: Bit, owner: Bit,
                     request: Bit, full: Bit, selected: Bit) -> Result:
            eligible = request & ~full & ~(valid & owner)
            grant = run & (~valid | ready) & selected
            commit = run & ready & valid & owner
            keep = grant | (run & valid & ~ready & owner)
            return Result([eligible, grant, commit, keep])
    return Page

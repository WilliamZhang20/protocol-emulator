"""Host and refill arbitration, then round-robin access within each bank."""
from peak import Peak, family, family_closure


@family_closure
def arbiter(family):
    Bit = family.Bit
    Mask = family.BitVector[5]
    Result = family.BitVector[10]

    class Arbiter(Peak):
        def __call__(self, req: Mask, upper: Mask, enable: Bit, rst_n: Bit) -> Result:
            # Two passes in priority order. A request above the last
            # winner has priority over every request in the wrap pass.
            free = enable & rst_n
            grant = [Bit(0)] * 5
            for requests in (req & upper, req):
                for i in range(5):
                    grant[i] = grant[i] | (free & requests[i])
                    free = free & ~requests[i]

            any_grant = Bit(0)
            above = []
            for bit in grant:
                above.append(any_grant)
                any_grant = any_grant | bit
            nxt = [rst_n & any_grant.ite(above[i], upper[i]) for i in range(5)]
            return Result(grant + nxt)
    return Arbiter


@family_closure
def access(family):
    """The read response is reserved from grant through return."""
    Bit = family.Bit
    Addr, Result = family.BitVector[11], family.BitVector[13]

    class Access(Peak):
        def __call__(self, mem_req: Bit, mem_we: Bit, mem_addr: Addr,
                     code_req: Bit, code_wait: Bit, code_addr: Addr) -> Result:
            mem = [code_req | (mem_req & ~code_wait), mem_we & ~code_req]
            return Result(mem + list(code_req.ite(code_addr, mem_addr)))
    return Access

"""PEak model of priority and wrap in the five-client SRAM banks."""
import magma as m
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


class dma_schedule(m.Circuit):
    io = m.IO(req=m.In(m.Bits[5]), upper=m.In(m.Bits[5]), enable=m.In(m.Bit),
              rst_n=m.In(m.Bit), result=m.Out(m.Bits[10]))
    io.result @= arbiter(family.MagmaFamily())()(io.req, io.upper, io.enable, io.rst_n)


if __name__ == '__main__':
    m.compile('schedule', dma_schedule, output='mlir-verilog')

"""A write must hold its payload until the physical strobe has closed."""
from peak import Peak, family_closure


@family_closure
def stage(family):
    Bit = family.Bit
    Addr, Byte, Result = [family.BitVector[n] for n in (11, 8, 22)]

    class Stage(Peak):
        def __call__(self, rst_n: Bit, clear: Bit, we: Bit, busy: Bit, strobe: Bit,
                     addr: Addr, data: Byte, held_addr: Addr, held_data: Byte) -> Result:
            write = we & ~busy
            payload = list(write.ite(addr, held_addr)) + list(write.ite(data, held_data))
            return rst_n.ite(Result(payload + [write, strobe, clear]), Result(0))
    return Stage

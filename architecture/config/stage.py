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


@family_closure
def static_byte(family):
    """Clamp boot-only latch inputs while the instruction bus is active."""
    Bit, Byte = family.Bit, family.BitVector[8]

    class StaticByte(Peak):
        def __call__(self, running: Bit, data: Byte) -> Byte:
            return running.ite(Byte(0), data)
    return StaticByte


@family_closure
def byte_enable(family):
    Bit, Address = family.Bit, family.BitVector[11]

    class ByteEnable(Peak):
        def __call__(self, strobe: Bit, addr: Address, target: Address) -> Bit:
            return strobe & (addr[8:] == target[8:]) & (addr[:8] == target[:8])
    return ByteEnable

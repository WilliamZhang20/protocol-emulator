"""Combinational event policy, shared by simulation and CIRCT."""
from peak import Peak, family, family_closure


@family_closure
def events(family):
    Bit = family.Bit
    Mode = family.BitVector[3]
    Actions = family.BitVector[8]

    class Events(Peak):
        def __call__(self, mode: Mode, start: Bit, stop: Bit, aux: Bit,
                     running: Bit, valid: Bit, last: Bit, due: Bit) -> Actions:
            low, high, counter = mode[0], mode[1], mode[2]
            # Counter stop is data. Timer stop has priority over start.
            restart_one = counter & high & low & (stop ^ last)
            restart_zero = (~high & low & ~stop) | (high & ~low & stop)
            load = ~stop & start & valid & ~running
            active = running & ~stop
            adjust = active & high & low & aux
            step = active & (high | ~(aux ^ low))
            expire = step & due
            capture = high & ~low
            return Actions([restart_one, restart_zero, load, adjust, step,
                            expire, capture, counter])
    return Events

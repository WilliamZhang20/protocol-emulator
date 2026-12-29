"""GPIO event selection, sticky history and pad drivers."""
from peak import Peak, family_closure

from architecture.primitives.mux import select


@family_closure
def gpio_group(family):
    Word, Group = family.BitVector[16], family.BitVector[4]

    class GPIOGroup(Peak):
        def __call__(self, events: Word, code: Word) -> Group:
            return Group([select(events, code[i:i+4]) for i in range(0, 16, 4)])
    return GPIOGroup


@family_closure
def flags(family):
    Bit = family.Bit
    Taps = family.BitVector[4]

    class Flags(Peak):
        def __call__(self, run: Bit, clear: Bit, events: Taps, seen: Taps) -> Taps:
            return (run & ~clear).ite(seen | events, Taps(0))
    return Flags


@family_closure
def pads(family):
    Bit = family.Bit
    Index, Taps, Drivers, Result = [family.BitVector[n] for n in (3, 4, 12, 16)]

    class Pads(Peak):
        def __call__(self, run: Bit, cfg: Drivers, signals: Taps) -> Result:
            oe, out = [Bit(0)]*8, [Bit(0)]*8
            for i in range(2):
                driver = cfg[6*i:6*i+6]
                enable = run & driver[0] & signals[2*i+1]
                value = signals[2*i] ^ driver[5]
                for pin in range(8):
                    drive = enable & (Index(driver[1:4]) == pin)
                    oe[pin] = oe[pin] | (drive & (driver[4] | ~value))
                    out[pin] = out[pin] | (drive & driver[4] & value)
            return Result(oe + out)
    return Pads

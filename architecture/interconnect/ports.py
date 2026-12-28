"""Physical tap selection, pad drive and sticky event history."""
from peak import Peak, family_closure
from architecture.peak_mux import select

from architecture.interconnect.pins import LOGIC, TEMPORAL


@family_closure
def gpio_group(family):
    Word, Group = family.BitVector[16], family.BitVector[4]

    class GPIOGroup(Peak):
        def __call__(self, events: Word, code: Word) -> Group:
            return Group([select(events, code[i:i+4]) for i in range(0, 16, 4)])
    return GPIOGroup


def input_bank(rows):
    @family_closure
    def bank(family):
        Bit = family.Bit
        Pool = family.BitVector[20]
        Code = family.BitVector[6*len(rows)]
        Result = family.BitVector[len(rows)]

        class Pins(Peak):
            def __call__(self, pool: Pool, code: Code) -> Result:
                outputs = []
                for i, row in enumerate(rows):
                    options = [pool[j] for j in row] + [Bit(0)] * (12-len(row))
                    outputs.append(select(options + list(pool[16:]), code[6*i:6*i+4]))
                return Result(outputs)
        return Pins
    return bank


logic_pins = input_bank(LOGIC)
temporal_pins = input_bank(TEMPORAL)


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


@family_closure
def connections(family):
    """Two adjacent bidirectional channels, each with two independent taps."""
    Tracks, Code, Pins = (family.BitVector[n] for n in (14, 8, 4))

    class Connections(Peak):
        def __call__(self, arrivals: Tracks, code: Code) -> Pins:
            h0 = [arrivals[i] for i in (1, 2, 4, 5)]
            h1 = [arrivals[i] for i in (1, 4, 5, 2)]
            v0 = [arrivals[i] for i in (7, 8, 9, 12)]
            v1 = [arrivals[i] for i in (8, 11, 12, 13)]
            return Pins([select(h0, code[:2]), select(h1, code[2:4]),
                         select(v0, code[4:6]), select(v1, code[6:8])])
    return Connections


@family_closure
def services(family):
    Pool, Code, Pins = (family.BitVector[n] for n in (16, 6, 2))

    class Services(Peak):
        def __call__(self, events: Pool, code: Code) -> Pins:
            return Pins([select(events[:8], code[:3]), select(events[8:], code[3:])])
    return Services


@family_closure
def phase_data(family):
    """Reuse already bound event inputs as serial data on selected rows."""
    Bit = family.Bit
    PC, Code, Events = (family.BitVector[n] for n in (2, 8, 3))

    class PhaseData(Peak):
        def __call__(self, pc: PC, code: Code, data: Bit, events: Events) -> Bit:
            choices = [data] + list(events)
            return select([select(choices, code[i:i+2]) for i in range(0, 8, 2)], pc)
    return PhaseData

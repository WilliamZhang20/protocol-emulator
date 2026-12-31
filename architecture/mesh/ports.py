"""Connection blocks, PE input banks and phase data selection."""
from peak import Peak, family_closure
from architecture.primitives.mux import select

from architecture.mesh.pins import LOGIC, TEMPORAL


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

    Result = family.BitVector[4]

    class PhaseData(Peak):
        def __call__(self, pc: PC, code: Code, data: Bit, events: Events,
                     previous: PC, enabled: Bit) -> Result:
            choices = [data] + list(events)
            selector = select([code[i:i+2] for i in range(0, 8, 2)], pc)
            # Delay the binding, never the wire sample itself.
            saved = enabled.ite(selector, PC(0))
            return Result([select(choices, selector), select(choices, previous)] + list(saved))
    return PhaseData

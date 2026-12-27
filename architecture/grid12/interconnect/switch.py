"""One GRID12 event switch. Boundary masks and track buffers are structural."""
from peak import Peak, family_closure

from architecture.peak_mux import select
from architecture.grid12.interconnect.fabric import LANES, forward


@family_closure
def switch(family):
    Bit = family.Bit
    Code = family.BitVector[56]
    Tracks = family.BitVector[14]
    Taps = family.BitVector[4]

    class Switch(Peak):
        def __call__(self, taps: Taps, arrivals: Tracks, code: Code) -> Tracks:
            outputs = []
            for direction, lanes in enumerate(LANES):
                inputs = [Bit(0), *taps] + [arrivals[k] for k in forward(direction)]
                inputs += [Bit(0)] * (16 - len(inputs))
                for k in lanes:
                    outputs.append(select(inputs, code[4*k:4*k+4]))
            return Tracks(outputs)
    return Switch

"""One GRID12 event switch. Boundary masks and track buffers are structural."""
from peak import Peak, family_closure

from architecture.peak_mux import select
from architecture.interconnect.fabric import LANES, forward


@family_closure
def switch(family):
    Bit = family.Bit
    Code = family.BitVector[56]
    Tracks = family.BitVector[14]
    Events = family.BitVector[16]
    Selectors = family.BitVector[12]
    Taps = family.BitVector[4]

    class Switch(Peak):
        def __call__(
            self, taps: Taps, arrivals: Tracks, code: Code, io_inputs: Events, io_sel: Selectors
        ) -> Tracks:
            # East and south can multicast the same channel at each lane index.
            channels = [select(io_inputs, io_sel[4*i:4*i+4]) for i in range(3)]
            outputs = []
            for direction, lanes in enumerate(LANES):
                inputs = [Bit(0), *taps] + [arrivals[k] for k in forward(direction)]
                inputs += [Bit(0)] * (16 - len(inputs))
                for k in lanes:
                    choices = inputs.copy()
                    if k < 3:
                        choices[8] = channels[k]
                    elif 10 <= k < 13:
                        choices[15] = channels[k-10]
                    outputs.append(select(choices, code[4*k:4*k+4]))
            return Tracks(outputs)
    return Switch

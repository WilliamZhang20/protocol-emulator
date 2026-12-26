"""GRID15 track selection. Each lane has four local injection points."""
from peak import Peak, family, family_closure

from architecture.peak_mux import select


@family_closure
def datapath(family):
    Bit = family.Bit
    Local = family.BitVector[4]
    Arrivals = family.BitVector[10]
    Code = family.BitVector[4]

    class Track(Peak):
        def __call__(self, taps: Local, arrivals: Arrivals, code: Code) -> Bit:
            # 0 disconnects. 1..4 inject. 5..14 continue or turn. 15 is reserved.
            return select([Bit(0), *taps, *arrivals, Bit(0)], code)
    return Track

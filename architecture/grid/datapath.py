"""GRID15 track selection. Each lane has four local injection points."""
from pathlib import Path
import sys

import magma as m
from peak import Peak, family, family_closure

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from peak_mux import select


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


class grid_track(m.Circuit):
    io = m.IO(taps=m.In(m.Bits[4]), arrivals=m.In(m.Bits[10]),
              code=m.In(m.Bits[4]), result=m.Out(m.Bit))
    io.result @= datapath(family.MagmaFamily())()(io.taps, io.arrivals, io.code)


if __name__ == '__main__':
    m.compile('step', grid_track, output='mlir-verilog')

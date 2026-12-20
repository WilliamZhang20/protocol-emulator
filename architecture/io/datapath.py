"""Condition a synchronized input or a software event."""
from pathlib import Path
import sys

import magma as m
from peak import Peak, family, family_closure

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from peak_mux import select


@family_closure
def datapath(family):
    Pins = family.BitVector[8]
    Field = family.BitVector[10]
    Bit = family.Bit

    class Event(Peak):
        def __call__(self, current: Pins, previous: Pins, field: Field, host: Bit) -> Bit:
            level = select(current, field[:3])
            old = select(previous, field[:3])
            fired = select([level, level & ~old, ~level & old, host], field[3:5])
            qualifier = select(current, field[5:8])
            return fired & (~field[8] | (qualifier ^ field[9]))
    return Event


class io_event(m.Circuit):
    io = m.IO(current=m.In(m.Bits[8]), previous=m.In(m.Bits[8]), field=m.In(m.Bits[10]),
              host=m.In(m.Bit), result=m.Out(m.Bit))
    io.result @= datapath(family.MagmaFamily())()(io.current, io.previous, io.field, io.host)


if __name__ == '__main__':
    m.compile('step', io_event, output='mlir-verilog')

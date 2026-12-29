"""Condition a synchronized input or a software event."""
from peak import Peak, family, family_closure

from architecture.primitives.mux import select


@family_closure
def datapath(family):
    Pins = family.BitVector[8]
    Field = family.BitVector[10]
    Bit = family.Bit

    class Event(Peak):
        def __call__(self, current: Pins, previous: Pins, field: Field, host: Bit) -> Bit:
            pin, mode = field[:3], field[3:5]
            qualifier_pin = field[5:8]
            qualify, invert = field[8], field[9]

            level = select(current, pin)
            previous_level = select(previous, pin)
            rising = level & ~previous_level
            falling = ~level & previous_level
            event = select([level, rising, falling, host], mode)
            allowed = select(current, qualifier_pin) ^ invert
            return event & (~qualify | allowed)
    return Event

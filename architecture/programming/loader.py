"""Ordered configuration stream. The host address register is the byte cursor."""
from peak import Peak, family_closure

from architecture.primitives.registers import register

EMPTY, ARMED, SHIFT, SEALED = range(4)
BASE = 0x1000
SIZE = 896


@family_closure
def image_loader(family):
    Bit = family.Bit
    State, Address, Op = [family.BitVector[n] for n in (2, 16, 3)]

    class ImageLoader(Peak):
        def __init__(self, current=None):
            self.state = register(family, State, current)

        def __call__(self, address: Address, command: Op, go: Bit,
                     held: Bit, clear: Bit, rst_n: Bit) -> Bit:
            state = self.state
            # Only a committed write advances the cursor. Command 6 changes
            # the nibble latch but never the address. A seek mid-stream
            # invalidates the image, including a seek to the final byte.
            write = go & (command == 2) & held & (address[12:16] == 1)
            shifting = state == SHIFT
            first = (state == ARMED) & (address == BASE)
            accept = rst_n & write & (shifting | first)
            last = address == BASE + SIZE - 1
            abort = write | (shifting & go & (command != 6))
            keep = ~abort & ~clear
            armed = clear | (keep & (state == ARMED))
            active = (accept & ~last) | (keep & shifting)
            valid = (accept & last) | (keep & (state == SEALED))
            self.state = State([rst_n & (armed | valid), rst_n & (active | valid)])
            return accept
    return ImageLoader


@family_closure
def loader(family):
    Bit = family.Bit
    State = family.BitVector[2]
    Address = family.BitVector[16]
    Op = family.BitVector[3]
    Result = family.BitVector[3]

    Engine = image_loader(family)

    class Loader(Peak):
        def __call__(self, state: State, address: Address, command: Op,
                     go: Bit, held: Bit, clear: Bit, rst_n: Bit) -> Result:
            unit = Engine(state)
            accepted = unit(address, command, go, held, clear, rst_n)
            return Result(list(unit.state) + [accepted])
    return Loader

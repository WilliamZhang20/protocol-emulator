"""Ordered configuration stream. The host address register is the byte cursor."""
from peak import Peak, family_closure

EMPTY, ARMED, SHIFT, SEALED = range(4)
BASE = 0x1000
SIZE = 896


@family_closure
def loader(family):
    Bit = family.Bit
    State = family.BitVector[2]
    Address = family.BitVector[16]
    Op = family.BitVector[3]
    Result = family.BitVector[3]

    class Loader(Peak):
        def __call__(self, state: State, address: Address, command: Op,
                     go: Bit, held: Bit, clear: Bit, rst_n: Bit) -> Result:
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
            return Result([rst_n & (armed | valid), rst_n & (active | valid), accept])
    return Loader

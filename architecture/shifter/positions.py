"""PEak specification for the shifter's modular RX and TX addresses."""
from peak import Peak, family, family_closure


@family_closure
def positions(family):
    Bit = family.Bit
    Word = family.BitVector[4]
    Pair = family.BitVector[8]

    class Positions(Peak):
        def __call__(self, index: Word, first: Word, last: Word,
                     reverse: Bit, advance: Bit) -> Pair:
            # Count from first or back from last using one subtractor.
            mask = Word([reverse] * 4)
            left = index ^ mask
            right = (mask & last) | (~mask & ~first)
            rx = left + right + Word(1)
            delta = Word([advance] + [advance & reverse] * 3)
            tx = rx + delta
            return rx.concat(tx)
    return Positions

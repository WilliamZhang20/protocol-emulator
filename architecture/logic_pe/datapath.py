"""Cascade logic PE. Source numbers follow the compiler's LUT30 encoding."""
from peak import Peak, family, family_closure

from architecture.primitives.mux import select
from architecture.logic_pe.isa import BANKS, LUT_BITS, decode


def evaluate(pool, instruction):
    """A is the low address bit, D the high bit."""
    address = [select([pool[i] for i in bank], selector)
               for bank, selector in zip(BANKS, instruction.selectors)]
    return select(instruction.truth, address)


def write_enable(bit, pins, instruction):
    return select([bit(1), *pins[:6], bit(0)], instruction.enable)


@family_closure
def datapath(family):
    Pool = family.BitVector[20]
    Field = family.BitVector[LUT_BITS]
    Pair = family.BitVector[2]

    class Lut(Peak):
        def __call__(self, pool: Pool, field: Field) -> Pair:
            instruction = decode(field)
            enabled = write_enable(family.Bit, pool, instruction)
            return Pair([evaluate(pool, instruction), enabled])
    return Lut

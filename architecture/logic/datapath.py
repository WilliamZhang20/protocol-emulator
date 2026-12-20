"""Cascade logic PE. Source numbers follow the compiler's LUT30 encoding."""
from pathlib import Path
import sys

import magma as m
from peak import Peak, family, family_closure

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from peak_mux import select

BANKS = ((1, 10, 17, 18), (2, 4, 9, 11),
         (3, 5, 6, 7, 8, 11, 13, 14), (0, 7, 10, 12, 14, 15, 16, 19))


@family_closure
def datapath(family):
    Pool = family.BitVector[20]
    Field = family.BitVector[30]
    Pair = family.BitVector[2]

    class Lut(Peak):
        def __call__(self, pool: Pool, field: Field) -> Pair:
            addr = [select([pool[i] for i in bank], field[a:b])
                    for bank, (a, b) in zip(BANKS, ((16, 18), (18, 20), (20, 23), (23, 26)))]
            enable = select([family.Bit(1)] + list(pool[:6]) + [family.Bit(0)], field[26:29])
            return Pair([select(field[:16], addr), enable])
    return Lut


class logic_lut(m.Circuit):
    io = m.IO(pool=m.In(m.Bits[20]), field=m.In(m.Bits[30]), result=m.Out(m.Bits[2]))
    io.result @= datapath(family.MagmaFamily())()(io.pool, io.field)


if __name__ == '__main__':
    m.compile('step', logic_lut, output='mlir-verilog')

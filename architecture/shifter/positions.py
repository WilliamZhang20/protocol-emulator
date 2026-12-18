"""PEak specification for the shifter's modular RX and TX addresses."""
from peak import Peak, family, family_closure
import magma as m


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


class shifter_positions(m.Circuit):
    io = m.IO(index=m.In(m.Bits[4]), first=m.In(m.Bits[4]), last=m.In(m.Bits[4]),
              reverse=m.In(m.Bit), advance=m.In(m.Bit), pair=m.Out(m.Bits[8]))
    io.pair @= positions(family.MagmaFamily())()(io.index, io.first, io.last,
                                               io.reverse, io.advance)


if __name__ == '__main__':
    from itertools import product
    py = family.PyFamily()
    model = positions(py)()
    w = py.BitVector[4]
    for i, first, last, rev, adv in product(range(16), range(4), range(16), range(2), range(2)):
        pair = model(w(i), w(first), w(last), py.Bit(rev), py.Bit(adv))
        rx = last-i if rev else i-first
        tx = last-i-adv if rev else i+adv-first
        assert int(pair) == (rx & 15) | ((tx & 15) << 4)
    m.compile('positions', shifter_positions, output='mlir-verilog')

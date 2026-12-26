"""Exhaust the frame positions used by the shifter."""
from positions import positions, family


def check():
    from itertools import product
    py = family.PyFamily()
    model = positions(py)()
    w = py.BitVector[4]
    for i, first, last, rev, adv in product(range(16), range(4), range(16), range(2), range(2)):
        pair = model(w(i), w(first), w(last), py.Bit(rev), py.Bit(adv))
        rx = last-i if rev else i-first
        tx = last-i-adv if rev else i+adv-first
        assert int(pair) == (rx & 15) | ((tx & 15) << 4)
    print('Shifter passed 4096 frame positions')


if __name__ == '__main__':
    check()

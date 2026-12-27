"""Exhaustively check the PEak interpreter against an integer round-robin model."""
from itertools import product
from architecture.memory.arbiter import arbiter, family


def check():
    py = family.PyFamily()
    step = arbiter(py)()
    for mask, req, en, rst in product(range(32), range(32), range(2), range(2)):
        eligible = (req & mask or req) if en and rst else 0
        grant = eligible & -eligible
        nxt = (32 - 2 * grant if grant else mask) if rst else 0
        got = step(py.BitVector[5](req), py.BitVector[5](mask), py.Bit(en), py.Bit(rst))
        assert int(got) == grant | (nxt << 5), (mask, req, en, rst, got)
    print('DMA arbiter passed 4096 combinations', flush=True)


if __name__ == '__main__':
    check()

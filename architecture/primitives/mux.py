"""Balanced bit selection shared by the PEak Python and Magma families."""


def select(bits, index):
    lanes = list(bits)
    assert len(lanes) == 1 << len(index)
    for bit in index:
        lanes = [bit.ite(b, a) for a, b in zip(lanes[::2], lanes[1::2])]
    return lanes[0]


def mux(sel, a, b):
    return [sel.ite(x,y) for x,y in zip(a,b)]

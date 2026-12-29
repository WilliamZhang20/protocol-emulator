"""Exhaust the two-bit output qualifier FSM using the production PEak model."""

from itertools import product

from architecture.logic_pe.tile import cycle


def check():
    from architecture.verification.fixtures import LUTS
    lut = int(LUTS['qualifier'][0], 16)
    assert cycle(lut, 0, run=False).next_q == 3
    for held, previous, sample in product(range(2), repeat=3):
        state = held | previous << 1
        step = cycle(lut, sample << 1, q=state)
        expected = sample if sample == previous else held
        assert step.outputs == state and step.next_q == expected | sample << 1
    print("PASS all four qualifier states and both input levels")


if __name__ == "__main__":
    check()

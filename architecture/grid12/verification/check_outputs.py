"""Exhaust the two-bit output qualifier FSM using the production PEak model."""

from itertools import product

from architecture.grid12.compiler.outputs import qualify
from architecture.logic.tile import cycle


def check():
    actors = []
    pads = qualify(actors, [(52, 2, 1)], (3 << 40) | (1 << 58), [1], lambda ref: ref)
    (actor,) = actors
    assert pads == [(52, actor.name, 0)]
    assert actor.bindings()[1] == ("2", 1)
    assert cycle(actor.lut, 0, run=False).next_q == 3
    for held, previous, sample in product(range(2), repeat=3):
        state = held | previous << 1
        step = cycle(actor.lut, sample << 1, q=state)
        expected = sample if sample == previous else held
        assert step.outputs == state and step.next_q == expected | sample << 1
    print("PASS all four qualifier states and both input levels")


if __name__ == "__main__":
    check()

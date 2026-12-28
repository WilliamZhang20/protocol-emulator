"""Lower two active-low pulse lines into two counted parity windows."""
from architecture.compiler.mapping import Actor, logic
from architecture.logic.isa import encode, truth_table
from architecture.pe.isa import Step


def receiver(first=13, second=13, pins=(0, 1, 2, 3)):
    if any(type(n) is not int or n <= 0 for n in (first, second)) or first + second > 65535:
        raise ValueError("invalid parity window lengths")
    if len(pins) != 4 or set(pins) != {0, 1, 2, 3}:
        raise ValueError("expected four distinct wide-link pins")
    zero, one, complete, valid = pins
    io = (16 | zero) | ((16 | one) << 10)
    io |= ((17 | (complete << 1)) << 40) | (1 << 58)
    io |= ((17 | (valid << 1)) << 46) | (1 << 70)
    actors = [
        Actor(name, "T", (Step("count", "COUNT", step="pulse"),), (count,),
              (("pulse", ("edges", 0)),), exports=("level", "pulse0"))
        for name, count in (("split", first), ("length", first + second))
    ]
    # Update parity on D1. The registered combined pulse advances both counters.
    mid = ("split", 0)
    actors.append(logic("edges", [mid, 20, 21, mid, 0, 0, 21, 20], [
        encode(truth_table(lambda a, b, c, d: a | b)),
        encode(truth_table(lambda one, late, _, q: q ^ (one & (1-late))),
               pins=("in1", "in2", "in3", "q1")),
        encode(truth_table(lambda one, late, q, _: q ^ (one & late)),
               pins=("in6", "in4", "q2", "in0")),
        encode(truth_table(lambda one, q, _, zero: q | (one & zero)),
               pins=("in6", "q3", "in3", "in7"))]))
    actors.append(logic("verdict", [("length", 1), ("edges", 1), ("edges", 2), ("edges", 3)], [
        encode(truth_table(lambda left, right, collision, _: (1-left) & right & (1-collision)),
               enable="in0"),
        encode(0xffff, enable="in0")]))
    return actors, io, [(52, "verdict", 1), (64, "verdict", 0)]

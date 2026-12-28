"""Pulse-width sensor reply with serial addition and MSB-first transmission."""

from architecture.compiler.framing import octet_fold
from architecture.compiler.lut import tile
from architecture.compiler.mapping import Actor, logic
from architecture.pe.isa import Step


def reverse_buffer(load, data, enable):
    # Adjacent register pairs must reach two distinct LUT selector banks.
    order = (0, 1, 3, 2, 4, 5, 7, 6)
    rows = []
    for i, q in enumerate(order):
        prev = f"q{order[i - 1]}" if i else data
        if i == 7:
            rows.append((q, [prev], lambda x: x, enable))
        else:
            rows.append((q, [load, prev, f"q{order[i + 1]}"], lambda l, a, b: a if l else b, enable))
    return tile("buffer", rows)


def sensor():
    rise, level = ("width", 0), ("width", 1)
    ready = ("reply", 0)
    byte = ("octet", 0)
    load = ("fetch", 0)
    serial, active = ("payload", 0), ("payload", 1)
    old = ("sum", 3)
    yield Actor("request", "T", (Step("qualify", "COUNT"),), (750,), clear=20, exports=("level",))
    yield Actor(
        "reply",
        "T",
        (
            Step("release", "DELAY", "qualified", "high", yes="ack"),
            Step("ack", "DELAY", param=1, yes="space"),
            Step("space", "DELAY", param=1, yes="send", emit=2),
            Step("send", "WAIT", "never"),
        ),
        (30, 80),
        (("qualified", ("request", 0)), ("high", 20)),
        exports=("pulse2", "pc0"),
    )
    yield Actor(
        "width",
        "T",
        (
            Step("low", "CLOCK", "begin", pred="bit", yes="one", no="zero"),
            Step("zero", "CLOCK", param=1, yes="low"),
            Step("one", "CLOCK", param=2, yes="low"),
        ),
        (50, 28, 70),
        (("begin", ready), ("bit", ("buffer", 0))),
        clear=("control", 0),
        exports=("rise", "level"),
    )
    yield Actor(
        "octet",
        "T",
        (Step("byte", "DELAY", step="rise"),),
        (8,),
        (("rise", rise),),
        exports=("pulse0",),
    )
    yield Actor(
        "fetch",
        "T",
        (Step("load", "DELAY", "start"),),
        (8,),
        (("start", ("control", 3)),),
        exports=("active",),
    )
    yield Actor(
        "payload",
        "S",
        (Step("send", "XFER", step="load"),),
        (8, 0, 0x8200),
        (("load", load),),
        exports=("serial", "active"),
        island=0,
    )
    yield logic("sum", [load, 0, active, 0, 0, 0, serial, ("adder", 0)], octet_fold(), upper=8)
    yield tile(
        "adder",
        [
            (0, [serial, old, "q0", load], lambda a, b, c, l: l & int(a + b + c >= 2)),
            (1, [rise, load], lambda a, b: a | b),
            (2, [active, serial, old], lambda v, b, s: b if v else s),
            (3, [load], lambda l: l),
        ],
    )
    yield reverse_buffer(("adder", 3), ("adder", 2), ("adder", 1))
    yield tile(
        "control",
        [
            (0, [active], lambda a: 1 - a, byte),
            (1, ["q0"], lambda a: a, byte),
            (4, ["q1"], lambda a: a, rise),
            (2, ["q4", level], lambda a, b: a | b),
            (3, [byte, ready], lambda a, b: a | b),
        ],
        upper=1,
    )

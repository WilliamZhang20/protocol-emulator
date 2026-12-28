"""Alternate clock and data roles on two wires and append the packet XOR."""

from architecture.compiler.framing import octet_fold
from architecture.compiler.lut import tile
from architecture.compiler.mapping import Actor, logic
from architecture.pe.isa import Step


def transmitter():
    tick = ("clock", 0)
    serial, active, last = ("payload", 0), ("payload", 1), ("payload", 2)
    delimiter, started = ("prefix", 0), ("prefix", 1)
    end0, end1 = ("end", 0), ("end", 1)
    side, gap = ("side", 0), ("octet", 0)
    half, shift, bit, sending = (("control", i) for i in range(4))
    yield Actor(
        "clock",
        "T",
        (Step("tick", "CLOCK", "start"),),
        (12,),
        (("start", active),),
        exports=("pulse0",),
    )
    yield Actor(
        "prefix",
        "T",
        (
            Step("sync", "DELAY", step="tick", yes="mark"),
            Step("mark", "DELAY", step="tick", param=1, yes="body"),
            Step("body", "WAIT", "never"),
        ),
        (9, 1),
        (("tick", tick),),
        exports=("pc0", "pc1"),
    )
    yield Actor(
        "octet",
        "T",
        (
            Step("data", "DELAY", "begin", "tick", yes="gap"),
            Step("gap", "DELAY", step="tick", param=1, yes="data"),
        ),
        (16, 1),
        (("begin", started), ("tick", tick)),
        exports=("pc0",),
    )
    yield Actor(
        "side",
        "T",
        (Step("swap", "CLOCK", step="shift"),),
        (1,),
        (("shift", shift),),
        exports=("level",),
    )
    yield Actor(
        "end",
        "T",
        (
            Step("checksum", "DELAY", "last", "tick", yes="stop"),
            Step("stop", "DELAY", step="tick", param=1, yes="release"),
            Step("release", "DELAY", step="tick", param=2, yes="idle"),
            Step("idle", "WAIT", "never"),
        ),
        (18, 3, 1),
        (("last", last), ("tick", tick)),
        exports=("pc0", "pc1"),
    )
    yield Actor(
        "payload",
        "S",
        (Step("send", "XFER", step="shift"),),
        (8, 0, 0x8200),
        (("shift", shift),),
        exports=("serial", "active", "pulse1"),
        island=0,
    )
    yield logic("xor", [shift, 0, active, 0, 0, 0, serial], octet_fold(), upper=8)
    yield tile(
        "control",
        [
            (1, [tick, "q0", "q3", gap], lambda t, h, d, g: t & h & d & (1 - g)),
            (0, ["q0", gap], lambda q, g: (1 - q) & (1 - g), tick),
            (2, [active, serial, ("xor", 3)], lambda v, b, x: b if v else x),
            (3, [started, end0, end1], lambda d, a, b: d & (1 - a) & (1 - b)),
        ],
    )
    yield tile(
        "symbols",
        [
            (0, [gap, side, bit, half], lambda g, s, b, h: g | (b if s else 1 - h)),
            (1, [gap, side, bit, half], lambda g, s, b, h: (1 - g) & (1 - h if s else b)),
        ],
    )
    # Data settles between ticks. Retiming B by one cycle frees a vertical lane.
    yield Actor(
        "relay",
        "S",
        tuple(Step(pc, "WAIT", pred="value", yes="one", no="zero") for pc in ("zero", "one")),
        events=(("value", ("symbols", 1)),),
        exports=("pc0",),
    )
    yield tile(
        "pads",
        [
            (2, [delimiter, end0, end1, half], lambda m, a, b, h: m | (a & (h | b))),
            (3, [delimiter, end0, end1, half], lambda m, a, b, h: b | ((1 - a) & (m | (1 - h)))),
            *[
                (
                    i,
                    [sending, ("relay", 0) if i else ("symbols", 0), f"q{i + 2}"],
                    lambda send, data, mark: 1 - (data if send else mark),
                    tick,
                )
                for i in range(2)
            ],
        ],
    )

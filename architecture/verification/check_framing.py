"""Check compiler-generated LUT transitions using the production PEak tile."""

import z3 as z

from architecture.compiler.framing import transmitter
from architecture.compiler.pulse_pair import receiver
from architecture.compiler.pulse_width import reverse_buffer
from architecture.logic.prove import bit, bv, prove, tile, word


def transition(model, actor, state, signals):
    pins = [bool(src) if src in (0, 1) else signals[src] for src in actor.bindings()]
    return z.simplify(
        z.substitute(
            model[0],
            (z.BitVec("cfg", 344), bv(actor.lut, 344)),
            (z.BitVec("q", 8), state),
            (z.BitVec("pins", 8), word(pins + [False] * (8 - len(pins)))),
            (z.Bool("rst_n"), z.BoolVal(True)),
            (z.Bool("run"), z.BoolVal(True)),
        )
    )


def check_buffer(model):
    actor = reverse_buffer(("load_pin", 0), ("data_pin", 0), ("enable_pin", 0))
    initial, payload = z.BitVecs("initial payload", 8)

    def step(state, load, data, enable=True):
        return transition(
            model,
            actor,
            state,
            {("load_pin", 0): load, ("data_pin", 0): data, ("enable_pin", 0): enable},
        )

    prove(z.Solver(), step(initial, z.Bool("load"), z.Bool("data"), False) != initial)
    state = initial
    for i in range(8):
        state = step(state, True, bit(payload, i))
    for i in reversed(range(8)):
        prove(z.Solver(), bit(state, 0) != bit(payload, i))
        state = step(state, False, False)
    print("PASS PEak pulse-width byte reversal and hold")


def check_crc(model):
    state = z.BitVec("remainder", 8)
    shift, data, active, feedback = z.Bools("shift data active feedback")
    pins = {
        ("sample", 0): shift,
        ("sample", 2): feedback,
        ("payload", 2): data,
        ("payload", 3): active,
        ("phase", 0): False,
        ("phase", 1): False,
        ("clock", 0): False,
        ("checksum", 3): bit(state, 7),
    }
    for poly in range(128, 256):
        actors = {a.name: a for a in transmitter(8, checksum="crc8", polynomial=poly)}
        if poly == 128:
            sample = transition(model, actors["sample"], state, pins)
            prove(z.Solver(), bit(sample, 2) != z.And(active, z.Xor(data, bit(state, 7))))
        nxt = transition(model, actors["checksum"], state, pins)
        taps = int(f"{poly:08b}"[::-1], 2)
        update = (state << 1) ^ z.If(feedback, bv(taps, 8), bv(0, 8))
        prove(z.Solver(), nxt != z.If(shift, update, state))
    print("PASS PEak CRC8 transitions for all 128 reflected polynomials")


def check_receiver(model):
    actors = {a.name: a for a in receiver()[0]}
    zero, one, second, done, left, right, collision = z.Bools(
        "zero one second done left right collision"
    )
    q = z.BitVec("state", 8)
    edges = transition(model, actors["edges"], q, {20: zero, 21: one, ("split", 0): second})
    expected = word(
        [
            z.Or(zero, one),
            z.Xor(bit(q, 1), z.And(one, ~second)),
            z.Xor(bit(q, 2), z.And(one, second)),
            z.Or(bit(q, 3), z.And(zero, one)),
        ]
    )
    prove(z.Solver(), z.Extract(3, 0, edges) != expected)
    verdict = transition(
        model,
        actors["verdict"],
        q,
        {("length", 1): done, ("edges", 1): left, ("edges", 2): right, ("edges", 3): collision},
    )
    result = word([z.And(~left, right, ~collision), z.BoolVal(True)])
    prev = z.Extract(1, 0, q)
    prove(z.Solver(), z.Extract(1, 0, verdict) != z.If(done, result, prev))
    print("PASS PEak pulse-pair parity, collision and verdict transitions")


def check(model, checksum, parity):
    actors = {a.name: a for a in transmitter(8, checksum=checksum, parity=parity)}

    def step(name, state, signals):
        return transition(model, actors[name], state, signals)

    q = z.BitVec("state", 8)
    data, active, carry, shift, edge, middle, low, high = z.Bools(
        "data active carry shift edge middle low high"
    )
    pins = {
        ("payload", 2): data,
        ("payload", 3): active,
        ("sample", 2): carry,
        ("sample", 0): shift,
        ("clock", 0): edge,
        ("clock", 1): middle,
        ("phase", 0): low,
        ("phase", 1): high,
        ("checksum", 3): bit(q, 7),
        ("sample", 1): shift,
        ("frame", 2): data,
    }
    nxt = step("checksum", q, pins)
    old = bit(q, 7)
    incoming = z.Xor(data, carry) if checksum == "sum8" else data
    expected = z.Concat(
        z.Extract(6, 0, q), z.If(z.Xor(old, z.And(active, incoming)), bv(1, 1), bv(0, 1))
    )
    prove(z.Solver(), nxt != z.If(shift, expected, q))

    sample = step("sample", q, pins)
    prove(
        z.Solver(), z.Or(bit(sample, 0) != z.And(edge, high, ~low), bit(sample, 1) != z.And(edge, ~low))
    )
    if checksum == "sum8":
        c = bit(q, 2)
        majority = z.Or(z.And(old, data), z.And(old, c), z.And(data, c))
        prove(z.Solver(), bit(sample, 2) != z.If(shift, z.And(high, majority), c))

    frame = step("frame", q, pins)
    selected = z.If(high, z.If(low, bit(q, 1), bit(q, 0)), ~low)
    update = z.If(high, z.Xor(bit(q, 1), bit(q, 0)), parity == "odd")
    prove(
        z.Solver(),
        z.Or(
            bit(frame, 0) != z.If(active, data, old),
            bit(frame, 1) != z.If(shift, update, bit(q, 1)),
            bit(frame, 2) != selected,
        ),
    )
    line = step("line", q, pins)
    prove(z.Solver(), bit(line, 0) != z.Xor(bit(q, 0), z.Xor(edge, z.And(middle, data))))
    print("PASS PEak LUT transitions", checksum, parity)


if __name__ == "__main__":
    model = tile()
    check_buffer(model)
    check_receiver(model)
    check_crc(model)
    for mode in ("xor8", "sum8"):
        for parity in ("odd", "even"):
            check(model, mode, parity)

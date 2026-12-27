"""Inductive progress and exclusion checks on compiled production arrays."""

import os
import tempfile

import z3 as z
from sim import image

from architecture.grid12.verification.formal_array import FrozenArray
from architecture.grid12.verification.prove_progress import bit, core


def prove(label, premises, claim):
    solver = z.Solver()
    solver.add(*premises)
    if solver.check() != z.sat:
        raise AssertionError(f"{label}: vacuous assumptions")
    solver.add(z.Not(claim))
    if solver.check() != z.unsat:
        raise AssertionError(label)
    print("PASS", label, flush=True)


def check(array, name, site, period, pc):
    data = bytes(
        s["value"]
        for s in image("x_" + name, "load")["load"]
        if 4096 <= s.get("addr", 0) < 4992
    )
    assert len(data) == 896
    keys = ["active", "entering", "level", "pc", "work"]
    r = array.specialize(
        data, ["run", "rst_n", "param_we", "taps"] + [core(site, k) for k in keys]
    )
    w = r.wire

    def reg(i, key):
        return w(i, core(site, key))

    def invariant(i):
        return z.And(
            reg(i, "active"),
            z.Not(reg(i, "entering")),
            reg(i, "pc") == pc,
            z.UGE(reg(i, "work"), 1),
            z.ULE(reg(i, "work"), period),
        )

    path = []
    for i in range(3):
        path += [r.step(i), w(i, "run"), w(i, "rst_n"), z.Not(w(i, "param_we"))]
    boot = [
        r.step(0),
        z.Not(w(0, "run")),
        w(0, "rst_n"),
        z.Not(w(0, "param_we")),
    ] + path[4:]
    first = 5000 if name == "cec" else period
    prove(
        name + " clock launch",
        boot,
        z.And(
            reg(2, "active"),
            reg(2, "pc") == 0,
            z.Not(reg(2, "entering")),
            z.Not(reg(2, "level")),
            reg(2, "work") == first,
        ),
    )
    count = reg(0, "work")
    prove(
        name + " clock progress",
        path + [invariant(0)],
        z.And(
            invariant(1),
            reg(1, "work") == z.If(count == 1, period, count - 1),
            reg(1, "level") == z.Xor(reg(0, "level"), count == 1),
        ),
    )
    if name != "cec":
        return
    initial = [reg(0, "active"), z.Not(reg(0, "entering")), reg(0, "pc") == 0]
    prove(
        "CEC first interval countdown",
        path + initial + [z.UGT(count, 1), z.ULE(count, first)],
        z.And(
            reg(1, "active"),
            z.Not(reg(1, "entering")),
            reg(1, "pc") == 0,
            reg(1, "work") == count - 1,
            reg(1, "level") == reg(0, "level"),
        ),
    )
    prove(
        "CEC timed phase handoff",
        path + initial + [count == 1],
        z.And(
            invariant(2),
            reg(2, "work") == period - 1,
            reg(2, "level") != reg(0, "level"),
            reg(1, "level") == reg(2, "level"),
        ),
    )
    # Decode both drive and OE selectors so a changed pin route fails closed.
    pins = {}
    for start in (856, 866, 876):
        group = int.from_bytes(data[start : start + 10], "little")
        for lane in range(2):
            driver = (group >> (40 + 6 * lane)) & 63
            if driver & 1:
                pin = (driver >> 1) & 7
                assert pin not in pins and driver & 32 == 0
                select = (group >> (52 + 12 * lane)) & 4095
                assert select >> 6 == 1
                pins[pin] = (driver >> 4, (select & 63) - 2)
    assert pins[0][0] == 0 and pins[2][0] == 1

    def high(i, pin):
        return bit(w(i, "taps"), pins[pin][1])

    prove("loss stays latched", path + [high(0, 2)], high(1, 2))
    prove("loss releases CEC", path + [high(0, 2)], high(2, 0))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        array = FrozenArray(os.getenv("YOSYS", "yosys"), tmp)
        check(array, "sd", 1, 64, 0)
        check(array, "mixed", 8, 120, 0)
        check(array, "cec", 7, 60000, 1)

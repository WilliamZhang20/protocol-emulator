"""Prove local output predecode against direct execution across a page write."""
from peak import family
from pysmt.shortcuts import Solver
import z3 as z

from architecture.sequencer.execute import sequencer
from architecture.sequencer.registers import WIDTH
from architecture.sequencer.paging import page_fence, tap_classes


def prove_taps():
    f = family.SMTFamily()
    pe = sequencer(f)
    ports = {k: t(name=k) for k, t in pe.input_t.field_dict.items()}
    state = f.BitVector[WIDTH](name="state")
    mode, owner, full, strobe = [f.Bit(name=k) for k in ("mode", "owner", "full", "strobe")]
    # State and owner describe the same edge. While the latch is open only
    # the unpublished half may differ from the preceding edge's snapshot.
    pc_half = state[1]
    offset = f.BitVector[4](name="offset")
    fence = page_fence(f)()(f.Bit(1), mode, pc_half, owner, full, strobe, offset)
    ports["parked"] = fence[6]
    prior = f.BitVector[80](name="prior")
    classes = tap_classes(f)()(prior, mode, owner, full, state[:2])
    direct, cached = pe(state), pe(state, classes)
    reference, actual = direct(*ports.values()), cached(*ports.values())
    with Solver(name="z3") as bridge:
        def expr(v):
            return bridge.converter.convert(v.value)

        solver = z.Solver()
        for half in range(2):
            part = slice(40*half, 40*half+40)
            same = expr(prior[part]) == expr(ports["code"][part])
            writable = z.And(expr(fence[2]), z.UDiv(expr(offset), 5) == half)
            solver.add(z.Or(same, writable))
        solver.add(z.Or(expr(reference.serial) != expr(actual.serial),
                        expr(reference.final_high) != expr(actual.final_high),
                        expr(reference.remaining) != expr(actual.remaining),
                        expr(reference.near_limit) != expr(actual.near_limit),
                        expr(direct.state) != expr(cached.state)))
        if solver.check() != z.unsat:
            raise AssertionError("registered taps changed a running PE")
    print("PASS mesh outputs and next state for arbitrary rows, PC, page ownership and live writes")

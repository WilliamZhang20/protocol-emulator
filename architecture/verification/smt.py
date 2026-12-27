"""Check a PEak expression against an independent Z3 specification."""
from pysmt.shortcuts import Solver
import z3 as z


def check(actual, expected, label):
    with Solver(name='z3') as bridge:
        expr = bridge.converter.convert(actual.value)
    solver = z.Solver()
    solver.add(expr != expected)
    status = solver.check()
    if status != z.unsat:
        raise ValueError((label, solver.model() if status == z.sat else status))

"""Bind small Boolean functions to the rotating input banks of a logic PE."""

from itertools import permutations

from architecture.compiler.mapping import logic
from architecture.logic.isa import PIN_BANKS, encode, truth_table


def tile(name, functions, upper=0):
    """Each row gives Q index, arguments, truth function and optional enable."""
    functions = tuple(functions)
    outputs = [row[0] for row in functions]
    if len(set(outputs)) != len(outputs) or not set(outputs) <= set(range(8)):
        raise ValueError(f"{name} needs distinct outputs in q0..q7")
    if any(len(row) not in (3, 4) or len(row[1]) > 4 for row in functions):
        raise ValueError(f"{name} requires at most four inputs and one enable per LUT")
    words = [0] * 8

    def place(index, pins):
        if index == len(functions):
            return pins
        q, args, fn, *gate = functions[index]
        for enable in range(6) if gate else (None,):
            bound = pins.copy()
            if gate:
                if pins[enable] not in (None, gate[0]):
                    continue
                bound[enable] = gate[0]
            for order in permutations(range(4), len(args)):
                fields = [bank[0] for bank in PIN_BANKS]
                for candidate in _bind(q, args, order, fields, bound):
                    result = place(index + 1, candidate)
                    if result is not None:
                        truth = truth_table(lambda *x, order=order: fn(*(x[j] for j in order)))
                        words[q] = encode(truth, pins=fields, enable=f"in{enable}" if gate else "always")
                        return result
        return None

    pins = place(0, [None] * 8)
    if pins is None:
        raise ValueError(f"{name}: LUT pin assignment failed")
    return logic(name, [v or 0 for v in pins], words, upper)


def _bind(q, args, order, fields, pins):
    """Try local feedback and rotated inputs while preserving earlier bindings."""
    if not args:
        yield pins
        return
    arg, bank = args[0], order[0]
    for sel in PIN_BANKS[bank]:
        fields[bank] = sel
        if isinstance(arg, str):
            if sel == arg:
                yield from _bind(q, args[1:], order[1:], fields, pins)
        elif sel.startswith("in"):
            i = int(sel[2:])
            i = (i + q) % 6 if i < 6 else i
            if pins[i] in (None, arg):
                bound = pins.copy()
                bound[i] = arg
                yield from _bind(q, args[1:], order[1:], fields, bound)

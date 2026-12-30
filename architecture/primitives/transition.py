"""Expose a clocked model's register inputs for lowering and arbitrary-state proofs."""
from hwtypes.adt import Product
from peak import Peak, family_closure


def adapter(engine, registers, *, before=None):
    """The only bridge to PEak signature internals. Insert Q at the declared boundary."""
    inputs = dict(engine.input_t.field_dict)
    if inputs.keys() & registers.keys():
        raise ValueError("register port shadows a model input")
    keys = list(inputs)
    index = len(keys) if before is None else keys.index(before)
    names = keys[:index] + list(registers) + keys[index:]
    stop = index + len(registers)
    ports = inputs | registers

    def decorate(evaluate):
        # PEak normally builds this Product from positional Python arguments.
        # The model already supplies those types, so no generated Python is needed.
        class Boundary(Peak):
            def __call__(self, *values):
                if len(values) != len(names):
                    raise TypeError(f"expected {len(names)} ports, got {len(values)}")
                unit = engine(*values[index:stop])
                pins = unit(*values[:index], *values[stop:])
                return evaluate(unit, pins)

            __call__.__annotations__ = evaluate.__annotations__
            if hasattr(evaluate, "_output_t"):
                __call__._output_t = evaluate._output_t
            __call__._input_t = Product.from_fields("Input", {k: ports[k] for k in names})

        Boundary.__module__ = engine.__module__
        Boundary.__name__ = evaluate.__name__
        return Boundary
    return decorate


def state_step(model, width, *, before=None, state_only=False):
    """The common single-register interface returns D followed by pre-edge pins."""
    @family_closure
    def boundary(family):
        engine = model(family)
        state = family.BitVector[width]
        pins, = engine.output_t.field_dict.values()
        result = state if state_only else family.BitVector[width + pins.size]

        @adapter(engine, {"current": state}, before=before)
        def step(unit, outputs) -> result:
            return unit.state if state_only else unit.state.concat(outputs)
        return step

    return boundary

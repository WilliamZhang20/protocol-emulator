"""Lower a combinational PEak family closure using its declared port types."""
import magma as m
from peak import family


def lower(model, module_name, path, *, output_port='result'):
    """Preserve port order and widths from the PEak call signature."""
    step = model(family.MagmaFamily())
    inputs = step.input_t.field_dict
    result, = step.output_t.field_dict.values()
    ports = {key: m.In(kind) for key, kind in inputs.items()}
    ports[output_port] = m.Out(result)

    class Circuit(m.Circuit):
        name = module_name
        io = m.IO(**ports)
        args = []
        for key in inputs:
            args.append(getattr(io, key))
        m.wire(step()(*args), getattr(io, output_port))

    m.compile(str(path), Circuit, output='mlir-verilog')

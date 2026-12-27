"""Lower a combinational PEak family closure using its declared port types."""
from io import StringIO
import re

import magma as m
from magma.backend.mlir.mlir_to_verilog import mlir_to_verilog
from peak import family


def scalar_muxes(lines):
    # Magma encodes a mux as a two-entry array. Use scalar Verilog muxes.
    arrays = {}
    for line in lines:
        create = re.fullmatch(r' *(%\w+) = hw.array_create (%\w+, %\w+ : i\d+)', line)
        get = re.fullmatch(r' *(%\w+) = hw.array_get (%\w+)\[(%\w+)\] : !hw.array<2xi\d+>, i1', line)
        if create:
            arrays[create[1]] = create[2]
        elif get:
            yield f'{get[1]} = comb.mux {get[3]}, {arrays[get[2]]}'
        elif 'hw.array' in line:
            raise ValueError(line)
        else:
            yield line


def lower(model, module_name, path, *, output_port='result', scalar=False):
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

    if not scalar:
        m.compile(str(path), Circuit, output='mlir-verilog')
        return
    m.compile(str(path), Circuit, output='mlir')
    lines = path.with_suffix('.mlir').read_text().splitlines()
    with path.with_suffix('.v').open('w') as out:
        mlir_to_verilog(StringIO('\n'.join(scalar_muxes(lines))), out)

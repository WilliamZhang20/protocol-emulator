"""Lower the family-polymorphic timer to CIRCT HW, Comb and Seq."""
from io import StringIO
from pathlib import Path
import re
from magma.backend.mlir.mlir_to_verilog import mlir_to_verilog
import magma as m
from peak import family
from spec import ports, state, transition


def circuit(w):
    def typ(n):
        return m.Bit if n == 1 else m.Bits[n]
    inputs = {k: m.In(typ(n)) for k,n in ports(w).items()}
    inputs.update({'q_'+k: m.In(typ(n)) for k,n in state(w).items()})
    outputs = {'d_'+k: m.Out(typ(n)) for k,n in state(w).items()}
    class Timer(m.Circuit):
        name = f'timer_{w}'
        io = m.IO(**inputs, **outputs, configured=m.Out(m.Bit))
        q = dict()
        i = dict()
        for k in state(w):
            q[k] = getattr(io, 'q_'+k)
        for k in ports(w):
            i[k] = getattr(io, k)
        d, status = transition(family.MagmaFamily(), w, q, i)
        for k in state(w):
            m.wire(d[k], getattr(io, 'd_'+k))
        io.configured @= status
    return Timer


def core(w, directory):
    """Close the state feedback loop with synchronous CIRCT registers."""
    path = Path(directory) / f'timer_{w}'
    m.compile(str(path), circuit(w), output='mlir')
    lines = path.with_suffix('.mlir').read_text().splitlines()
    regs = state(w)
    inputs = dict(clk=1, rst_n=1, **ports(w))
    signature = [f'in %{k}: i{n}' for k, n in inputs.items()]
    signature += [f'out {k}: i{n}' for k, n in regs.items()] + ['out configured: i1']
    outputs = lines[-3].strip().split(' : ')
    values = outputs[0].split('hw.output ')[1].split(', ')
    names = re.findall(r'out (\w+):', lines[1])
    if names != ['d_'+k for k in regs] + ['configured'] or len(values) != len(names):
        raise ValueError('Unexpected Magma output layout')
    body = [lines[0].replace('omitVersionComment', 'omitVersionComment,disallowLocalVariables'), f"hw.module @timer_{w}({', '.join(signature)}) {{",
            '%clock = seq.to_clock %clk', '%one = hw.constant 1 : i1',
            '%reset = comb.xor %rst_n, %one : i1',
            f'%zero = hw.constant 0 : i{w}', '%off = hw.constant 0 : i1']
    for (key, n), value in zip(regs.items(), values):
        reset = '%off' if n == 1 else '%zero'
        body.append(f'%q_{key} = seq.compreg {value}, %clock reset %reset, {reset} : i{n}')
    # Magma encodes a mux as a two-entry array. Use scalar Verilog muxes.
    arrays = {}
    for line in lines[2:-3]:
        create = re.fullmatch(r' *(%\w+) = hw.array_create (%\w+, %\w+ : i\d+)', line)
        get = re.fullmatch(r' *(%\w+) = hw.array_get (%\w+)\[(%\w+)\] : !hw.array<2xi\d+>, i1', line)
        if create:
            arrays[create[1]] = create[2]
        elif get:
            body.append(f'{get[1]} = comb.mux {get[3]}, {arrays[get[2]]}')
        elif 'hw.array' in line:
            raise ValueError(line)
        else:
            body.append(line)
    result = ['%q_'+k for k in regs] + [values[-1]]
    body.extend(['hw.output ' + ', '.join(result) + ' : ' + outputs[1], '}', '}'])
    stream = StringIO()
    mlir_to_verilog(StringIO('\n'.join(body)), stream)
    return stream.getvalue().replace('always_ff ', 'always ')

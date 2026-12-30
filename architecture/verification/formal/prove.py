"""Symbolic postconditions for the same PEak kernels lowered to GRID12 RTL."""
import argparse
from pathlib import Path
import subprocess
import tempfile

import z3 as z
from pysmt.shortcuts import Solver
from peak import family

from architecture.verification.formal.smt import check
from architecture.verification.formal.prove_powerup import prove_powerup
from architecture.verification.formal.prove_taps import prove_taps
from architecture.sequencer.decode import phase_control
from architecture.blocks import BLOCKS, module
from architecture.serial_pe.datapath import line_step
from architecture.timer_pe.datapath import timer_step
from architecture.verification.formal.prove_state import check_role


def bit(value):
    return z.If(value, z.BitVecVal(1, 1), z.BitVecVal(0, 1))


def decoder(f):
    word = z.BitVec('word', 20)
    events = z.BitVec('events', 6)
    pool = z.Concat(events, z.BitVecVal(2, 2))

    def field(high, low):
        return z.Extract(high, low, word)

    def event(low):
        return z.Extract(0, 0, z.LShR(pool, z.ZeroExt(5, field(low + 2, low))))

    pred = event(8)
    dest = z.If(pred == 1, field(7, 6), field(5, 4))
    pulse = z.BitVecVal(1, 4) << z.ZeroExt(2, field(1, 0))
    expected = z.Concat(field(19, 17), field(3, 2), pulse, dest, pred, event(11), event(14))
    decode = phase_control(f)()
    inputs = f.BitVector[6](name='events')
    instr = f.BitVector[20](name='word')
    check(decode(instr, inputs), expected, 'all 20-bit instructions and event vectors')
    print('PASS symbolic event selection, branches and tags')


def serial(f):
    names = 'line din tx rx stuffing'
    line, din, tx, rx, stuffing = z.Bools(names)
    ones = z.BitVec('ones', 3)
    actual = line_step(f)()(f.BitVector[3](name='ones'), *(f.Bit(name=n) for n in names.split()))
    stuffed = z.And(stuffing, ones == 6)
    bad = z.And(rx, stuffed, line == din)
    next_line = z.If(rx, din, z.If(z.Or(stuffed, z.Not(tx)), z.Not(line), line))
    next_count = z.If(z.Or(stuffed, z.If(rx, line != din, z.Not(tx))), 0 * ones, ones + 1)
    check(actual, z.Concat(next_count, bit(next_line), bit(bad), bit(stuffed)), 'NRZI')
    print('PASS symbolic transmit and receive beats, stuffing, errors and rollover')


def timer(f):
    names = 'count phase period'
    count, phase, period = z.BitVecs(names, 16)
    actual = timer_step(f)()(*(f.BitVector[16](name=n) for n in names.split()), f.Bit(name='correct'))
    p, span = z.ZeroExt(1, phase), z.ZeroExt(1, period)
    late = z.UGT(z.ZeroExt(1, count), p + z.LShR(span, 1))
    raw = z.If(late, p + span, p)
    limit = z.If(z.UGT(raw, 65535), 65535, z.If(raw == 0, 1, raw))
    check(actual, z.If(z.Bool('correct'), z.Extract(15, 0, limit), count - 1), 'timer')
    print('PASS symbolic decrement, phase midpoint and saturation')


def lowered(f, model, module, yosys, rtl='src/temporal_pe.v', *, per_bit=False):
    """Compare the shipped module directly to the symbolic PEak interpretation."""
    step = model(f)
    inputs = {name: kind(name=f"{module}_input_{name}") for name, kind in step.input_t.field_dict.items()}
    value = step()(*inputs.values())
    ports = list(step.output_t.field_dict)
    if ports == [0]:
        ports = ["result"]
    values = value if isinstance(value, tuple) else (value,)
    if len(ports) != len(values) or tuple(ports) != getattr(value, "_fields", tuple(ports)):
        raise ValueError(f"{module}: inconsistent result ports")
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / 'kernel.smt2'
        subprocess.run([yosys, '-q', '-p',
                        f'read_verilog -sv "{rtl}"; prep -top {module}; '
                        f'write_smt2 -wires "{path}"'], check=True)
        source = path.read_text()
    source += f'(declare-const dut_state |{module}_s|)\n'
    for name, arg in inputs.items():
        sort = 'Bool' if isinstance(arg, f.Bit) else f'(_ BitVec {len(arg)})'
        source += f'(declare-const {module}_input_{name} {sort})\n'
        source += f'(assert (= {module}_input_{name} (|{module}_n {name}| dut_state)))\n'
    for port, value in zip(ports, values):
        prove_port(f, module, source, port, value, per_bit)
    print(f'PASS PEak SMT matches emitted {module}')


def prove_port(f, module, source, port, value, per_bit):
    with Solver(name='z3') as bridge:
        expected = bridge.converter.convert(value.value)
    output = z.Bool('emitted') if isinstance(value, f.Bit) else z.BitVec('emitted', len(value))
    source += f'(declare-const emitted {output.sort().sexpr()})\n'
    wire = f'(|{module}_n {port}| dut_state)'
    # Yosys emits a Boolean even for a single-bit vector port.
    if not isinstance(value, f.Bit) and len(value) == 1:
        wire = f'(ite {wire} #b1 #b0)'
    source += f'(assert (= emitted {wire}))\n'
    solver = z.Solver()
    solver.from_string(source)
    if solver.check() != z.sat:
        raise RuntimeError(f'{module} has no legal inputs')
    # Independent lane queries avoid exponential case splits across unrelated muxes.
    for i in (range(len(value)) if per_bit else [None]):
        mismatch = (output != expected if i is None else
                    z.Extract(i, i, output) != z.Extract(i, i, expected))
        solver.push()
        solver.add(mismatch)
        status = solver.check()
        if status != z.unsat:
            raise AssertionError((module, port, i, solver.model() if status == z.sat else status))
        solver.pop()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--yosys', default='yosys')
    args = parser.parse_args()
    prove_powerup(args.yosys)
    prove_taps()
    for proof in (decoder, serial, timer):
        proof(family.SMTFamily())
    for kernel in BLOCKS['temporal_pe'][1]:
        lowered(family.SMTFamily(), kernel, module(kernel, 'temporal_pe'), args.yosys)
    for role in range(2):
        check_role(args.yosys, role)

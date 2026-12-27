"""Prove the production paired logic tile and optionally check packed images."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from pysmt.shortcuts import Solver
import z3 as z

from peak import family

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from architecture.logic.isa import ADJACENT_BASE, ALT_ENABLE, assemble
from architecture.logic.tile import lower, paired_tile, unpack

bv = z.BitVecVal
ite = z.If


def bit(x, k):
    return z.Extract(k, k, x) == 1


def word(bits):
    return z.Concat(*[ite(b, bv(1, 1), bv(0, 1)) for b in reversed(bits)])


def prove(solver, mismatch):
    solver.add(mismatch)
    status = solver.check()
    if status == z.sat:
        raise ValueError(f"counterexample {solver.model()}")
    if status != z.unsat:
        raise RuntimeError(solver.reason_unknown())


def tile():
    """Interpret the architecture symbolically, with no proof-only tile logic."""
    f = family.SMTFamily()
    fields = [('cfg', 344), ('pins', 8), ('q', 8), ('h', 4), ('hmask', 4), ('hdata', 4)]
    inputs = [f.BitVector[w](name=name) for name, w in fields]
    controls = [f.Bit(name=n) for n in ('rst_n', 'run', 'hw')]
    result = unpack(paired_tile(f)()(*inputs, *controls))
    with Solver(name='z3') as solver:
        return tuple(solver.converter.convert(x.value) for x in result)


def rtl(model, yosys):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'tile.smt2'
        lower(Path(tmp) / 'paired')
        generated = Path(tmp) / 'paired.smt2'
        subprocess.run([yosys, '-q', '-p',
                        f'read_verilog -sv "{tmp}/paired.v"; prep -top paired_step; '
                        f'write_smt2 -wires "{generated}"'], check=True)
        subprocess.run([yosys, '-q', '-p',
                        'read_verilog -sv -DLUT_CASCADE src/logic_pe.v; '
                        'chparam -set PAIRED_LUTS 1 logic_pe; prep -top logic_pe -flatten; '
                        f'dffunmap; write_smt2 -wires "{path}"'], cwd=ROOT, check=True)
        source = path.read_text() + generated.read_text()
    source += """
(declare-const s |logic_pe_s|)
(declare-const t |logic_pe_s|)
(declare-const comb |paired_step_s|)
(assert (|logic_pe_t| s t))
"""
    for name, width in [('cfg', 344), ('in', 8), ('q', 8), ('h', 4), ('hw', 1),
                        ('hdata', 4), ('hmask', 4), ('run', 1), ('rst_n', 1),
                        ('next_q', 8), ('next_h', 4), ('loc', 4)]:
        var = 'pins' if name == 'in' else name
        sort = 'Bool' if width == 1 else f'(_ BitVec {width})'
        state = 't' if name.startswith('next_') else 's'
        source += f'(declare-const {var} {sort})\n'
        source += f'(assert (= {var} (|logic_pe_n {name.removeprefix("next_")}| {state})))\n'
        if state == 's' and name != 'loc':
            source += f'(assert (= {var} (|paired_step_n {var}| comb)))\n'
    source += '(declare-const lowered (_ BitVec 16))\n'
    source += '(assert (= lowered (|paired_step_n result| comb)))\n'
    solver = z.Solver()
    solver.from_string(source)
    if solver.check() != z.sat:
        raise RuntimeError('empty RTL transition relation')
    shipped = z.Concat(z.BitVec('next_h', 4), z.BitVec('loc', 4), z.BitVec('next_q', 8))
    expected = z.Concat(*reversed(model))
    prove(solver, z.Or(shipped != expected, z.BitVec('lowered', 16) != expected))
    print('PASS paired tile: PEak SMT, Magma/CIRCT and production RTL agree for arbitrary state, configuration and inputs')


def lookup(table, address):
    if len(table) != 1 << len(address):
        raise ValueError('invalid truth table length')
    if all(x == table[0] for x in table):
        return bv(table[0], 6)
    half = len(table) // 2
    return ite(address[-1], lookup(table[half:], address[:-1]),
               lookup(table[:half], address[:-1]))


def check_tile(model, cfg, trace):
    order, regs = trace['inputs'], trace['registers']
    for mapping in (order, regs):
        if sorted(mapping) != list(range(8)):
            raise ValueError('invalid binding')
    pins, q, h = z.BitVec('pins', 8), z.BitVec('q', 8), z.BitVec('h', 4)
    rst, run = z.Bools('rst_n run')
    x = [bit(pins, i) for i in order]
    state = [bit(q, i) for i in regs]
    spec = trace['spec']
    if trace['wide']:
        row = lookup(spec, x + state[4:6])
        expected = [z.And(rst, bit(row, i)) for i in range(4)]
        expected += [z.And(rst, run, bit(row, i)) for i in (4, 5)]
        # Q6/Q7 are scratch. Their current values remain unconstrained.
    else:
        pool = x[:6] + state + [bit(h, j) for j in range(4)] + [False, True]
        enables = [True] + x[:6] + [False]
        expected = []
        for i in range(8):
            lut = spec[i] if i < len(spec) else {}
            address = [pool[j] for j in lut.get('select', [0]*4)]
            d = bit(z.LShR(bv(lut.get('truth', 0), 16), z.ZeroExt(12, word(address))), 0)
            enabled = enables[lut.get('enable', 0)]
            expected.append(ite(z.And(rst, run), ite(enabled, d, state[i]),
                                bool(lut.get('init', 0))))
    nxt, loc = [z.simplify(z.substitute(expr, (z.BitVec('cfg', 344), bv(cfg, 344))))
                for expr in model[:2]]
    solver = z.Solver()
    if trace['mirror']:
        spare, src = trace['mirror']
        if trace['wide'] or not (4 <= spare < 8 and 0 <= src < 4):
            raise ValueError('invalid mirror')
        # The eliminated private register must be unobservable even before
        # assuming that the replacement mirror tracks its public source.
        for i, value in enumerate(expected):
            if i != spare:
                prove(z.Solver(), value != z.substitute(value, (q, q ^ (1 << regs[spare]))))
        expected[spare] = expected[src]
        solver.add(state[spare] == state[src])
    prove(solver, z.Or(loc != word(state[:4]),
                       *[bit(nxt, regs[i]) != e for i, e in enumerate(expected)]))


def images(model, paths):
    seen = set()
    for path in paths:
        words = path.read_text().split()
        if len(words) != 277 or any(len(w) != 8 for w in words):
            raise ValueError(f'{path}: expected 8848-bit image')
        bits = int(''.join(reversed(words)), 16)
        if bits.bit_length() > 8848:
            raise ValueError(f'{path}: nonzero image padding')
        traces = json.loads(path.with_suffix('.proof.json').read_text())
        if len(traces) != 3:
            raise ValueError(f'{path}: missing tile')
        for cell, trace in enumerate(traces):
            tile_bits = bits >> (512 * cell)
            selectors = trace.pop('selectors')
            for k, dest in enumerate(trace['inputs']):
                if (selectors >> (5*k)) & 31 != (tile_bits >> (192+5*dest)) & 31:
                    raise ValueError(f'{path} cell {cell}: sink {k} mismatch')
            cfg = ((tile_bits >> 368) & ((1 << 144)-1)
                   | ((tile_bits >> 48) & ((1 << 144)-1)) << 144
                   | ((tile_bits >> 312) & ((1 << 56)-1)) << 288)
            key = cfg, json.dumps(trace, sort_keys=True)
            if key not in seen:
                try:
                    check_tile(model, cfg, trace)
                except ValueError as error:
                    raise ValueError(f'{path} cell {cell}: {error}') from error
                seen.add(key)
    print(f'PASS {len(paths)} images, {3*len(paths)} tiles, {len(seen)} distinct proofs')


def extended_bindings(model):
    """Recheck the compiler's extended_feedback fixture from the native compiler."""
    # Physical Q1, Q5, Q2, Q3 expose four logical parity registers.
    cfg = assemble([0, 0x04cc6996, 0x0fcb6996, 0x1bcf6996, 0, 0x14486996],
                   upper_outputs=2, adjacent_outputs=1, alternate=True)
    functions = [([6, 8, 0, 7], 2), ([1, 2, 9, 8], 4),
                 ([9, 4, 3, 8], 1), ([8, 7, 4, 3], 5)]
    trace = dict(inputs=[2, 0, 5, 6, 7, 1, 3, 4], registers=[1, 5, 2, 3, 0, 4, 6, 7],
                 wide=False, mirror=[], spec=[
                     dict(truth=0x6996, select=pins, enable=enable)
                     for pins, enable in functions])
    check_tile(model, cfg, trace)
    for offset in (ADJACENT_BASE, ALT_ENABLE):
        try:
            check_tile(model, cfg ^ (1 << offset), trace)
        except ValueError as error:
            if str(error).startswith('counterexample'):
                continue
            raise
        raise RuntimeError(f'unobserved route change at bit {offset}')
    print('PASS packed alternate enables and adjacent outputs')


def negative_controls(model):
    # Empty LUTs clear every register. Each mutation must produce a witness.
    identity = list(range(8))
    trace = dict(inputs=identity, registers=identity, mirror=[], wide=False, spec=[])
    check_tile(model, 0, trace)
    for offset in (0, 26, 29, 240, 244):
        try:
            check_tile(model, 1 << offset, trace)
        except ValueError as error:
            if str(error).startswith('counterexample'):
                continue
            raise
        raise RuntimeError(f'undetected configuration mutation at bit {offset}')
    print('PASS negative controls for truth, enable, reset and output selection')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--yosys', default='yosys')
    parser.add_argument('images', nargs='*', type=Path)
    args = parser.parse_args()
    model = tile()
    rtl(model, args.yosys)
    negative_controls(model)
    extended_bindings(model)
    if args.images:
        images(model, args.images)

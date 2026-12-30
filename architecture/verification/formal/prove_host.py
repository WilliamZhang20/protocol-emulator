"""One-edge equivalence of the full host across the refill timer recoding."""
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory


def remaining(pipe, start, length, width):
    """Newest asserted history bit determines the remaining guard interval."""
    value = f'(_ bv0 {width})'
    for i in reversed(range(length)):
        bit = start + i
        value = f'(ite (= ((_ extract {bit} {bit}) {pipe}) #b1) (_ bv{length-i} {width}) {value})'
    return value


def compare_host(yosys, reference, candidate):
    statements = []
    signals = {}
    for side, folder in [('old', reference), ('new', candidate)]:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'host.smt2'
            script = (f'read_verilog -nosynthesis -sv -DGRID12 -DLUT_CASCADE '
                      f'"{folder}/host_interface.v" "{folder}/grid12_loader.v"; '
                      'hierarchy -top host_interface; proc; memory_map; flatten; '
                      f'rename host_interface {side}; write_smt2 -wires "{path}"')
            subprocess.run([yosys, '-q', '-p', script], check=True)
            source = path.read_text()
        statements += [source, f'(declare-const {side}0 |{side}_s|)',
                       f'(declare-const {side}1 |{side}_s|)',
                       f'(assert (|{side}_t| {side}0 {side}1))']
        signals[side] = {(kind, name): int(width) for kind, name, width in
                         re.findall(r'; yosys-smt2-(input|output|register) (\S+) (\d+)', source)}

    def match(kind, name, edge):
        old, new = [f'(|{side}_n {name}| {side}{edge})' for side in ('old', 'new')]
        widths = tuple(signals[side][kind, name] for side in ('old', 'new'))
        if kind == 'register' and widths == (9, 5) and name in pipes:
            old = f'(concat {remaining(old, 3, 6, 3)} {remaining(old, 0, 3, 2)})'
        elif widths[0] != widths[1]:
            raise ValueError(f'Unexpected width change for {name}')
        return f'(= {old} {new})'

    pipes = {'playback[0].pipe', 'playback[1].pipe'}
    if signals['old'].keys() != signals['new'].keys() or not all(
            ('register', p) in signals['new'] for p in pipes):
        raise ValueError('Host register or port set changed')
    checks = []
    for kind, name in signals['old']:
        if kind != 'output':
            statements.append(f'(assert {match(kind, name, 0)})')
        if kind != 'input':
            checks.append(match(kind, name, int(kind == 'register')))
    # Require a satisfiable relation before proving it inductive.
    statements += ['(check-sat)', f'(assert (not (and {" ".join(checks)})))', '(check-sat)']
    result = subprocess.run(['z3', '-in'], input='\n'.join(statements), text=True,
                            capture_output=True, check=True)
    if result.stdout.split() != ['sat', 'unsat']:
        raise AssertionError(f'Host equivalence failed: {result.stdout}')
    print('PASS host outputs and next state including both delivery guards')

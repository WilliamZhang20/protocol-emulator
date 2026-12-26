"""Check integration at the production PE register boundary for arbitrary current state."""
from pathlib import Path
import subprocess
import tempfile

import z3 as z


def transition(yosys, role, fields):
    # Treat configuration latch outputs as free inputs. This includes every
    # program, parameter set and PC without modeling a particular load trace.
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'step.smt2'
        subprocess.run([yosys, '-q', '-p',
                        'read_verilog -formal -sv src/temporal_pe.v src/config_block.v src/config_latch.v; '
                        f'chparam -set ROLE {role} temporal_pe; hierarchy -top temporal_pe; proc; '
                        'blackbox *config_block*; flatten; expose -evert c:instructions c:operands; '
                        f'opt_clean; dffunmap; write_smt2 -wires "{path}"'], check=True)
        source = path.read_text()
    source += '(declare-const now |temporal_pe_s|)\n(declare-const after |temporal_pe_s|)\n'
    source += '(assert (|temporal_pe_t| now after))\n'
    signals = {}
    for name, width in fields.items():
        wire = name.removeprefix('next_')
        state = 'after' if name.startswith('next_') else 'now'
        sort = 'Bool' if width == 1 else f'(_ BitVec {width})'
        source += f'(declare-const {name} {sort})\n'
        source += f'(assert (= {name} (|temporal_pe_n {wire}| {state})))\n'
        signals[name] = z.Bool(name) if width == 1 else z.BitVec(name, width)
    solver = z.Solver()
    solver.from_string(source)
    return solver, signals


def prove(solver, condition, result, name):
    solver.push()
    solver.add(condition)
    if solver.check() != z.sat:
        raise AssertionError(f'unreachable proof condition: {name}')
    solver.add(z.Not(result))
    status = solver.check()
    if status != z.unsat:
        raise AssertionError((name, solver.model() if status == z.sat else status))
    solver.pop()


def check_role(yosys, role):
    fields = {'instructions.q': 80, 'pc': 2, 'ins': 20, 'op': 3, 'constants': 48,
              'work': 16, 'next_work': 16}
    flags = 'rst_n run clear active step sample'
    if role != 1:
        flags += ' entering din'
    if role != 0:
        flags += ' beat issue room tx_valid last line next_line din next_late_end'
        fields.update(ones=3, next_ones=3, dest=2, launch_data=16)
    fields.update(dict.fromkeys(flags.split(), 1))
    solver, s = transition(yosys, role, fields)

    def b(value, index):
        return z.Extract(index, index, value) == 1

    for pc in range(4):
        word = z.Extract(20*pc+19, 20*pc, s['instructions.q'])
        if role == 1:
            # The omitted latch reads zero regardless of the written bit.
            word = z.Concat(z.Extract(19, 19, word), z.Extract(19, 19, word),
                            z.Extract(17, 0, word))
        prove(solver, s['pc'] == pc, s['ins'] == word, f'role {role} row {pc}')

    enabled = z.And(s['rst_n'], s['run'], z.Not(s['clear']))
    cfg, work = s['constants'], s['work']
    if role != 1:
        phase = z.ZeroExt(1, z.Extract(47, 32, cfg))
        span = z.ZeroExt(1, z.Extract(31, 16, cfg))
        late = z.UGT(z.ZeroExt(1, work), phase + z.LShR(span, 1))
        raw = z.If(late, phase + span, phase)
        corrected = z.Extract(15, 0, z.If(z.UGT(raw, 65535), 65535, z.If(raw == 0, 1, raw)))
        sync = z.And(role == 0, s['sample'])
        # Expiry may reload the next interval. Test it separately when sync wins.
        tick = z.And(enabled, s['op'] == 4, s['active'], z.Not(s['entering']), s['step'])
        prove(solver, z.And(tick, s['din']), s['next_work'] == work, 'clock hold')
        prove(solver, z.And(tick, z.Not(s['din']), z.Or(work != 1, sync)),
              s['next_work'] == z.If(sync, corrected, work - 1), 'clock update')
    if role != 0:
        shift = s['op'] == 6
        frame = z.Or(shift, s['op'] == 7)
        launch = z.And(s['issue'], s['room'], z.Or(shift, s['tx_valid']),
                       z.Or(z.Not(s['active']), z.And(s['last'], s['dest'] == s['pc'])))
        complete = z.And(enabled, s['op'] == 7, b(cfg, 42), s['last'], s['room'])
        prove(solver, True, s['next_late_end'] == complete, 'reserve delayed sample only with room')
        beat = z.And(s['active'], s['beat'])
        line, ones = s['line'], s['ones']
        nrzi, man = b(cfg, 45), b(cfg, 46)
        start = z.And(launch, z.Not(s['active']))
        half = z.If(start, False, z.Xor(line, beat))
        prove(solver, z.And(enabled, frame, man, z.Not(nrzi)), s['next_line'] == half,
              'Manchester phase including coincident finish and launch')
        rx = z.And(shift, z.Not(b(cfg, 43)))
        skip = z.And(b(cfg, 44), ones == 6)
        data = z.If(rx, line == s['din'], b(work, 14))
        updated = z.If(rx, s['din'], z.Xor(line, z.Or(skip, z.Not(data))))
        first = b(s['launch_data'], 15)
        reload_tx = z.And(launch, z.Not(rx))
        polarity = z.If(reload_tx, z.Xor(z.And(s['active'], line), z.Not(first)),
                        z.If(start, False, z.If(beat, updated, line)))
        length = z.If(reload_tx, z.If(first, z.If(s['active'], ones + 1, 1), 0),
                      z.If(start, 0, z.If(beat, z.If(z.Or(skip, z.Not(data)), 0, ones + 1), ones)))
        prove(solver, z.And(enabled, frame, nrzi, z.Not(man)),
              z.And(s['next_line'] == polarity, s['next_ones'] == length), 'NRZI next state')
        prove(solver, z.Not(enabled), z.And(z.Not(s['next_line']), s['next_ones'] == 0),
              'clear and reset')
    print('PASS register boundary', 'TSF'[role])

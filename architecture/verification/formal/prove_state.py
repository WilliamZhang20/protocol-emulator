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
        # Preserve internal observations even when ROLE makes some bits unused.
        probes = ' '.join('w:' + name for name in fields if not name.startswith('next_'))
        subprocess.run([yosys, '-q', '-p',
                        'read_verilog -formal -DSYNTHESIS -sv tools/equiv/models.v src/temporal_pe.v src/config_block.v src/config_latch.v; '
                        f'chparam -set ROLE {role} temporal_pe; hierarchy -top temporal_pe; proc; '
                        f'blackbox *config_block*; setattr -set keep 1 {probes}; '
                        'flatten; expose -evert c:instructions c:operands; '
                        f'opt_clean; dffunmap; write_smt2 -wires "{path}"; '
                        'sat -verify -seq 2 -set-init-undef -set-at 1 rst_n 0 '
                        '-prove-skip 1 -prove current[95:0] 0'], check=True)
        source = path.read_text()
    source += '(declare-const now |temporal_pe_s|)\n(declare-const after |temporal_pe_s|)\n'
    source += '(assert (|temporal_pe_t| now after))\n'
    fields['parked'] = 1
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
    # Publication and branch selection must use the same edge, even when parked.
    taps = z.Solver()
    taps.from_string(source + """
      (define-fun target_pc () (_ BitVec 2) (|temporal_pe_n pc| after))
      (define-fun visible () Bool
        (or (not (|temporal_pe_n paging| now)) (|temporal_pe_n next_full| now)
            (= (|temporal_pe_n next_owner| now) (= ((_ extract 1 1) target_pc) #b1))))
      (define-fun rows () (_ BitVec 80) (|temporal_pe_n instructions.q| now))
      (define-fun opcode () (_ BitVec 3)
        ((_ extract 19 17) (bvlshr rows (bvmul ((_ zero_extend 78) target_pc) (_ bv20 80)))))
      (define-fun expected () (_ BitVec 2)
        (ite visible (ite (bvuge opcode #b110) #b10
          (ite (= ((_ extract 2 1) opcode) #b01) #b01 #b00)) #b00))
      (assert (distinct (|temporal_pe_n classes| after) expected))""")
    if taps.check() != z.unsat:
        raise AssertionError('tap cache must describe the committed PC and page')
    # Prove the blocked destination cannot launch, even with arbitrary code.
    pc = lambda state: f'(|temporal_pe_n pc| {state})'
    check = z.Solver()
    check.from_string(source + f'''
      (assert parked)
      (assert (|temporal_pe_n run| now))
      (assert (|temporal_pe_n rst_n| now))
      (assert (not (|temporal_pe_n clear| now)))
      (assert (or (distinct {pc('now')} {pc('after')})
                  (distinct (|temporal_pe_n pulse| after) #b0000)
                  (|temporal_pe_n tx_ready| now)))''')
    if check.check() != z.unsat:
        raise AssertionError('blocked row must not retire or consume TX')
    if role == 1:
        # Include parked rows. The SG13 clear must preserve the PEak D input.
        reset = z.Solver()
        reset.from_string(source + """
          (define-fun count () (_ BitVec 5) (|temporal_pe_n bits_left| after))
          (assert (or
            (distinct count ((_ extract 62 58) (|temporal_pe_n next_state| now)))
            (and (not (and (|temporal_pe_n rst_n| now) (|temporal_pe_n run| now)))
                 (distinct count #b00000))))""")
        if reset.check() != z.unsat:
            raise AssertionError('serial frame count reset or update mismatch')
    solver.add(z.Not(signals['parked']))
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


def serial_config(s):
    """Independent mode byte when selected, preserving all three operand words."""
    policy = s['policy']
    modes = z.If(z.Extract(8, 8, policy) == 1, z.Extract(7, 0, policy),
                 z.Extract(47, 40, s['constants']))
    return z.Concat(modes, z.Extract(39, 0, s['constants']))


def prove_handoff(solver, s, enabled):
    """Check the compiler's actual row encoding against the serial register updates."""
    from architecture.verification.fixtures import vector
    code = vector('transfer')
    # The transfer fixture uses ordinary serial mode, with or without a split operand.
    running = z.And(enabled, s['instructions.q'] == int.from_bytes(code, 'little'),
                    z.Extract(47, 40, serial_config(s)) == 0)
    terminal = z.Extract(2, 2, s['events']) == 1
    finish = z.Extract(3, 3, s['events']) == 1
    final = z.And(running, s['pc'] == 0, s['last'])
    prove(solver, z.And(final, terminal),
          z.And(s['next_pc'] == 1, z.Not(s['next_active']), s['next_pulse'] == 1,
                z.Not(s['tx_ready'])), 'last word cannot consume another byte')
    prove(solver, z.And(final, z.Not(terminal)), s['next_pc'] == 0, 'word loop')
    waiting = z.And(running, s['pc'] == 1, z.Not(s['active']))
    prove(solver, waiting, z.And(s['next_pc'] == 1, s['next_active'] == finish,
                                 s['next_pulse'] == 0), 'wait for host release')
    for pc, dest in ((1, 2), (2, 0)):
        tick = z.And(running, s['pc'] == pc, s['active'], z.Not(s['entering']))
        prove(solver, z.And(tick, s['work'] == 1),
              z.And(s['next_pc'] == dest, s['next_pulse'] == 1 << pc,
                    z.Not(s['next_active'])), f'phase {pc} handoff')
        prove(solver, z.And(tick, z.UGT(s['work'], 1)),
              z.And(s['next_work'] == s['work'] - 1, s['next_pc'] == pc,
                    s['next_pulse'] == 0), f'phase {pc} countdown')


def prove_isa(solver, s, role):
    """Decode directly from ten little-endian bytes, independent of PEak slices."""
    code = s['instructions.q']
    events = z.Concat(s['events'], z.BitVecVal(2, 2))
    operands = z.Concat(s['live'], s['constants'])
    for pc in range(4):
        base = 20 * pc
        def field(start, width):
            return z.Extract(base + start + width - 1, base + start, code)

        def event(start):
            index = z.ZeroExt(5, field(start, 3))
            return z.Extract(0, 0, z.LShR(events, index)) == 1

        predicate = event(8)
        dest = z.If(predicate, field(6, 2), field(4, 2))
        tag = z.BitVecVal(1, 4) << z.ZeroExt(2, field(0, 2))
        shift = z.ZeroExt(62, field(2, 2)) << 4
        arg = z.Extract(15, 0, z.LShR(operands, shift))
        decode = z.And(s['ins'] == field(0, 20), s['op'] == field(17, 3),
                       s['launch'] == event(14), s['step'] == event(11),
                       s['pred'] == predicate, s['dest'] == dest,
                       s['tag'] == tag, s['arg'] == arg)
        prove(solver, s['pc'] == pc, decode, f'role {role} ISA row {pc}')
    enabled = z.And(s['rst_n'], s['run'], z.Not(s['clear']))
    prove(solver, z.And(enabled, s['op'] == 0),
          z.And(s['next_pc'] == z.If(s['launch'], s['dest'], s['pc']),
                s['next_pulse'] == z.If(s['launch'], s['tag'], 0)),
          'WAIT retirement and tag')
    advancing = z.And(enabled, s['active'], z.Not(s['entering']), s['step'])
    retire = z.And(s['next_pc'] == s['dest'], s['next_pulse'] == s['tag'])
    for opcode, name in enumerate(('DELAY', 'COUNT', 'STREAK', 'CLOCK', 'TIMEOUT'), 1):
        expiry = z.And(advancing, s['op'] == opcode, s['work'] == 1, s['dest'] != s['pc'],
                       z.Not(s['param_we']), z.Not(s['sample']), z.Not(s['din']))
        if opcode == 3:
            expiry = z.And(expiry, z.Extract(31, 31, s['constants']) == 1)
        prove(solver, expiry, z.And(retire, z.Not(s['next_active'])), name + ' expiry')
    prove(solver, z.And(enabled, s['op'] == 5, s['pred'], s['active']),
          z.And(retire, z.Not(s['next_active'])), 'TIMEOUT event priority')
    prove(solver, z.And(advancing, s['op'] == 3, z.Not(s['param_we']),
                        s['din'] == (z.Extract(31, 31, s['constants']) == 1)),
          z.And(s['next_work'] == s['arg'], s['next_pulse'] == 0, s['next_pc'] == s['pc']),
          'STREAK restart')
    if role == 1:
        for opcode, name in ((6, 'SHIFT'), (7, 'XFER')):
            done = z.And(enabled, s['op'] == opcode, s['last'])
            prove(solver, done, z.And(s['next_pc'] == s['dest'],
                  s['next_pulse'] & s['tag'] == s['tag']), name + ' completion')
            prove(solver, z.And(done, z.Not(s['room'])), s['next_fault'], name + ' overrun')
    print('PASS all 20-bit decodes, event vectors, operands and opcode retirement checks', 'TS'[role])


def check_role(yosys, role):
    fields = {'instructions.q': 80, 'pc': 2, 'ins': 20, 'op': 3, 'constants': 48,
              'work': 16, 'next_work': 16}
    fields.update(events=6, dest=2, tag=4, arg=16, live=16, next_pc=2, next_pulse=4)
    flags = 'rst_n run clear active step sample launch pred next_active param_we'
    flags += ' entering din'
    if role != 0:
        flags += ' beat issue room tx_valid last line next_line din next_late_end'
        fields.update(policy=10, ones=3, next_ones=3, launch_data=16)
    if role == 1:
        flags += ' next_fault tx_ready'
    fields.update(dict.fromkeys(flags.split(), 1))
    solver, s = transition(yosys, role, fields)

    def b(value, index):
        return z.Extract(index, index, value) == 1

    prove_isa(solver, s, role)
    enabled = z.And(s['rst_n'], s['run'], z.Not(s['clear']))
    if role == 1:
        prove_handoff(solver, s, enabled)
    cfg, work = s['constants'], s['work']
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
        cfg = serial_config(s)
        shift = s['op'] == 6
        frame = z.Or(shift, s['op'] == 7)
        launch = z.And(s['issue'], z.Or(shift, z.And(s['room'], s['tx_valid'])),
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
    print('PASS register boundary', 'TS'[role])

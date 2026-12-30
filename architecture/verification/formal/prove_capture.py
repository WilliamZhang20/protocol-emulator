"""Translation validation of a guarded eight-bit receive image at the array boundary."""
import argparse
from pathlib import Path
import subprocess
import tempfile

import z3 as z

from architecture.verification.formal.array_model import FrozenArray, Relation
from architecture.verification.formal.prove_state import prove


def rtl(yosys, wd, source, module, signals):
    path = Path(wd) / (module + '.smt2')
    subprocess.run([yosys, '-q', '-p',
                    f'read_verilog -sv -DGRID12 src/{source}.v; '
                    f'prep -top {module} -flatten; dffunmap; write_smt2 -wires "{path}"'],
                   check=True)
    return Relation(path.read_text(), signals.split(), module)


def ports(yosys, wd, image, lsb, pin):
    io = rtl(yosys, wd, 'io_pe', 'io_pe', 'cfg pins meta sync prev out run')
    s = z.Solver()
    s.add(io.step(0), io.wire(0, 'cfg') == int.from_bytes(image[856:861], 'little'))
    level = z.Extract(pin, pin, io.wire(0, 'sync'))
    previous = z.Extract(pin, pin, io.wire(0, 'prev'))
    prove(s, io.wire(0, 'run'),
          z.And(io.wire(1, 'meta') == io.wire(0, 'pins'),
                io.wire(1, 'sync') == io.wire(0, 'meta'),
                io.wire(1, 'prev') == io.wire(0, 'sync'),
                z.Extract(1, 0, io.wire(1, 'out')) == z.Concat(level, previous & ~level)),
          'registered falling edge and sampled level')

    payload = rtl(yosys, wd, 'temporal_soc', 'temporal_payload', 'raw fmt framing result')
    ingress = rtl(yosys, wd, 'temporal_soc', 'temporal_ingress',
                  'pending transfer gated gate_open run data result sample space')
    # Eight chronological bits followed by the stop bit, independent of byte order.
    raw = payload.wire(0, 'raw')
    expected = z.Concat(*[z.Extract(i, i, raw) for i in
                          (range(1, 9) if lsb else range(8, 0, -1))])
    s = z.Solver()
    s.add(payload.wire(0, 'fmt') == image[4*64 + 33],
          payload.wire(0, 'framing') == image[4*64 + 17])
    if image[853] & 15 != 5 or image[292] & 127 != 80:
        raise AssertionError('expected site 4 writer and its stop tap')
    def port(name):
        return ingress.wire(0, name)

    s.add(port('run'), port('gated'), port('gate_open') == (z.Extract(0, 0, raw) == 1),
          port('data') == z.Extract(23, 16, payload.wire(0, 'result')))
    pending = z.Extract(3, 3, port('result')) == 1
    data = z.Extract(12, 5, port('result'))
    prove(s, z.And(z.Not(port('pending')), port('transfer')),
          z.And(pending == port('gate_open'), data == expected), 'byte order and conditional write')
    prove(s, z.And(port('pending'), z.Not(port('transfer'))),
          z.And(pending == z.Not(port('space')), data == port('sample')), 'held write')
    print('PASS synchronized trigger, payload order, stop gate and stalled writer')


def check(array, image, guard, period):
    if len(image) != 896 or not (1 <= guard <= 65535 and 2 <= period <= 255):
        raise ValueError("expected a boot image and representable cycle counts")
    prefix = 'cell_block[4].programmable.tile.core.'
    names = 'pc active work entering divider bits_left receive format lead late_end rx_data rx_valid fault'
    r = array.specialize(image, [prefix + n for n in names.split()] +
                         ['rst_n', 'run', 'events', 'rx_ready', 'taps'])

    def q(t, name):
        return r.wire(t, prefix + name)

    def bit(t, name, index):
        return z.Extract(index, index, r.wire(t, name)) == 1

    # One invariant per source phase. Admission is a stutter charged to
    # the first sample interval. A completed word may coexist with idle.
    def state(t, pc, active):
        return z.And(q(t, 'pc') == pc, q(t, 'active') == active,
                     z.Not(q(t, 'entering')), z.Not(q(t, 'late_end')), z.Not(q(t, 'fault')))

    def idle(t):
        return state(t, 0, False)

    def waiting(t, ticks):
        return z.And(state(t, 0, True), q(t, 'work') == ticks)

    def collecting(t, count, ticks, history):
        return z.And(state(t, 1, True), q(t, 'bits_left') == count,
                     q(t, 'divider') == ticks, q(t, 'receive') == history,
                     z.Extract(15, 7, q(t, 'format')) == period << 1, z.Not(q(t, 'lead')))

    s = z.Solver()
    s.add(r.step(0))
    valid = q(1, 'rx_valid')
    silent = z.Not(valid)
    prove(s, z.Not(r.wire(0, 'rst_n')), z.And(idle(1), silent), 'reset')
    s.add(r.wire(0, 'rst_n'), r.wire(0, 'run'), bit(0, 'rx_ready', 4))
    start, high = bit(0, 'events', 0), bit(0, 'events', 1)
    prove(s, idle(0), z.And(silent, z.If(start, waiting(1, guard), idle(1))), 'idle')
    ticks = q(0, 'work')
    if guard > 1:
        prove(s, z.And(waiting(0, ticks), z.UGT(ticks, 1), z.ULE(ticks, guard)),
              z.And(silent, waiting(1, ticks - 1)), 'guard countdown')
    # A synchronous falling-edge event cannot coincide with a high sampled level.
    prove(s, z.And(waiting(0, 1), high, z.Not(start)), z.And(silent, idle(1)), 'reject')
    prove(s, z.And(waiting(0, 1), z.Not(high)), z.And(silent, state(1, 1, False)), 'accept')
    prove(s, state(0, 1, False), z.And(silent, collecting(1, 9, period - 1, 0)), 'admit')

    left, divider, history = (q(0, n) for n in ('bits_left', 'divider', 'receive'))
    frame = z.And(collecting(0, left, divider, history), z.UGE(left, 1), z.ULE(left, 9))
    prove(s, z.And(frame, z.UGT(divider, 1), z.ULE(divider, period)),
          z.And(silent, collecting(1, left, divider - 1, history)), 'sample countdown')
    appended = z.Concat(z.Extract(14, 0, history), z.If(high, z.BitVecVal(1, 1), z.BitVecVal(0, 1)))
    prove(s, z.And(frame, divider == 1, left != 1),
          z.And(silent, collecting(1, left - 1, period, appended)), 'sample exactly once')
    prove(s, z.And(frame, divider == 1, left == 1),
          z.And(idle(1), valid, q(1, 'rx_data') == appended, bit(1, 'taps', 16) == high),
          'stop becomes the write predicate')
    print(f'PASS guarded capture, guard {guard}, period {period}, all histories and stop levels')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('image', type=Path)
    parser.add_argument('--yosys', default='yosys')
    parser.add_argument('--guard', type=int, required=True)
    parser.add_argument('--period', type=int, required=True)
    parser.add_argument('--pin', type=int, choices=range(4), required=True)
    parser.add_argument('--order', choices=('msb', 'lsb'), required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as wd:
        image = args.image.read_bytes()
        check(FrozenArray(args.yosys, wd), image, args.guard, args.period)
        ports(args.yosys, wd, image, args.order == 'lsb', args.pin)


if __name__ == '__main__':
    main()

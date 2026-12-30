"""Induction over a configured serial receiver, from synchronized events to DMA."""
import json

import z3 as z

from architecture.verification.formal.array_model import FrozenArray
from architecture.verification.formal.prove_capture import rtl
from architecture.verification.formal.prove_state import prove


def receiver(array, image, width):
    prefix = 'cell_block[4].programmable.tile.core.'
    fields = 'pc active entering bits_left receive format lead late_end rx_data rx_valid fault'
    r = array.specialize(image, [prefix + n for n in fields.split()] +
                         ['rst_n', 'run', 'events', 'rx_ready'])

    def q(t, name):
        return r.wire(t, prefix + name)

    def bit(name, pos):
        return z.Extract(pos, pos, r.wire(0, name)) == 1

    def base(t):
        return z.And(q(t, 'pc') == 0, z.Not(q(t, 'entering')), z.Not(q(t, 'late_end')),
                     z.Not(q(t, 'fault')))

    def frame(t, left, history):
        return z.And(base(t), q(t, 'active'), q(t, 'bits_left') == left,
                     z.Extract(15, 5, q(t, 'format')) == 0, z.Not(q(t, 'lead')), q(t, 'receive') == history)

    solver = z.Solver()
    solver.add(r.step(0))
    valid = q(1, 'rx_valid')
    prove(solver, z.Not(r.wire(0, 'rst_n')),
          z.And(base(1), z.Not(q(1, 'active')), z.Not(valid)), 'reset')
    solver.add(r.wire(0, 'rst_n'), r.wire(0, 'run'))
    ready = bit('rx_ready', 4)
    pulse, data = bit('events', 4), bit('events', 0)
    left, history = q(0, 'bits_left'), q(0, 'receive')
    active = z.And(frame(0, left, history), z.UGE(left, 1), z.ULE(left, width))
    pending = z.And(q(0, 'rx_valid'), z.Not(ready))
    appended = z.Concat(z.Extract(14, 0, history), z.If(data, z.BitVecVal(1, 1), z.BitVecVal(0, 1)))
    prove(solver, z.And(base(0), z.Not(q(0, 'active')), z.Not(q(0, 'rx_valid'))),
          z.And(frame(1, width, 0), z.Not(valid)), 'arm')
    prove(solver, z.And(active, z.Not(pulse)), frame(1, left, history), 'wait')
    prove(solver, z.And(active, pulse, left != 1), frame(1, left - 1, appended), 'sample')
    prove(solver, z.And(active, z.Not(z.And(pulse, left == 1))),
          z.And(valid == pending, z.Implies(pending, q(1, 'rx_data') == q(0, 'rx_data'))),
          'hold or retire previous word')
    prove(solver, z.And(active, pulse, left == 1, z.Not(pending)),
          z.And(frame(1, width, 0), valid, q(1, 'rx_data') == appended), 'commit and restart')
    prove(solver, z.And(active, pulse, left == 1, pending),
          z.And(q(1, 'fault'), valid, q(1, 'rx_data') == q(0, 'rx_data')), 'overrun')


def gpio(io, image, clock, data, rising):
    for base, pin in ((856, data), (866, clock)):
        solver = z.Solver()
        solver.add(io.step(0), io.wire(0, 'cfg') == int.from_bytes(image[base:base+5], 'little'))
        level = z.Extract(pin, pin, io.wire(0, 'sync')) == 1
        prev = z.Extract(pin, pin, io.wire(0, 'prev')) == 1
        event = level if base == 856 else z.And(level != prev, level == rising)
        prove(solver, True, z.And(
            io.wire(1, 'meta') == io.wire(0, 'pins'),
            io.wire(1, 'sync') == io.wire(0, 'meta'),
            io.wire(1, 'prev') == io.wire(0, 'sync'),
            (z.Extract(0, 0, io.wire(1, 'out')) == 1) == z.And(io.wire(0, 'run'), event)),
            'synchronized GPIO level and edge')


def certificate(base, width, clock, data, rising, buffer, capacity, hz):
    """Check independent deployment requirements and all configuration bytes."""
    image = base.with_suffix('.bin').read_bytes()
    claim = json.loads(base.with_suffix('.certificate.json').read_text())
    expected = {
        'schema': 'aligned-byte-v1', 'site': 4, 'clock_hz': hz,
        'route': {'clock': clock, 'data': data, 'edge': int(rising),
                  'clock_event': 4, 'data_event': 0},
        'schedule': {'row': 0, 'next': 0, 'width': width, 'arm_cycles': 1, 'pending_words': 1},
        'dma': {'buffer': buffer, 'descriptor': 0x2008, 'base': 0, 'bytes': capacity},
    }
    if claim != expected or not 0 < capacity <= 2047 or not 8 <= width <= 16:
        raise AssertionError('capture contract mismatch')
    if clock == data or clock not in range(4) or data not in range(4) or len(image) != 896:
        raise AssertionError('invalid GPIOs or image length')
    # Whitelist one SHIFT row, local GPIO bindings, taps and the west writer.
    # Format semantics are checked separately against the generated payload RTL.
    allowed = bytearray(896)
    allowed[256:259] = (0xc5100).to_bytes(3, 'little')
    allowed[270], allowed[280], allowed[285] = 64, 13, 48
    allowed[287:289] = bytes((17, 104))
    allowed[273] = image[273]
    allowed[289], allowed[304], allowed[853] = image[289], width, 5
    allowed[856], allowed[866] = data, clock | (8 if rising else 16)
    if image != allowed or (image[289] & ~13) or (image[273] & ~56):
        raise AssertionError('unexpected configuration outside capture contract')
    return image


class StreamProof:
    """Reuse induction only when every array configuration bit is identical."""

    def __init__(self, yosys, wd):
        self.array = FrozenArray(yosys, wd)
        self.io = rtl(yosys, wd, 'io_pe', 'io_pe', 'cfg pins meta sync prev out run')
        self.array_keys = set()
        self.pin_keys = set()

    def check(self, image, width, clock, data, rising):
        key = (width, bytes((image[i] >> j) & 1 for i, j in self.array.bits.values()))
        if key not in self.array_keys:
            receiver(self.array, image, width)
            self.array_keys.add(key)
        pins = (image[856:871], clock, data, rising)
        if pins not in self.pin_keys:
            gpio(self.io, image, clock, data, rising)
            self.pin_keys.add(pins)

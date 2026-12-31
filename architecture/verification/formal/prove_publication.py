"""Inductive refinement of raw RX history by a registered formatted byte."""
import argparse
import tempfile

import z3 as z

from architecture.sequencer.registers import STATE
from architecture.verification.formal.prove_capture import rtl
from architecture.verification.formal.prove_state import prove


def check(yosys, wd):
    pe = rtl(yosys, wd, 'temporal_pe', 'temporal_transition',
             'serial_site current next_state rst_n run capture_word frame_events')
    endpoint = rtl(yosys, wd, 'temporal_soc', 'temporal_endpoint',
                   'events active pending enabled result')
    fmt = rtl(yosys, wd, 'temporal_soc', 'temporal_payload', 'fmt framing raw shift result')
    store = rtl(yosys, wd, 'temporal_soc', 'temporal_publishbyte',
                'current events enabled data result')
    s = z.Solver()
    events = pe.wire(0, 'frame_events')
    running = z.And(pe.wire(0, 'rst_n'), pe.wire(0, 'run'))
    published = z.Extract(3, 2, events) != 0
    lo = STATE.offsets['rx_data']
    old = z.Extract(lo + 15, lo, pe.wire(0, 'current'))
    new = z.Extract(lo + 15, lo, pe.wire(0, 'next_state'))
    # Dedicated timers have no frame history. Establish the invariant
    # before using it, keeping arbitrary serial state and both site roles.
    timer = z.Not(pe.wire(0, 'serial_site'))
    late = STATE.offsets['late_end']
    empty = z.And(old == 0, z.Extract(late, late, pe.wire(0, 'current')) == 0)
    next_empty = z.And(new == 0, z.Extract(late, late, pe.wire(0, 'next_state')) == 0)
    prove(s, z.And(timer, z.Not(running)), next_empty, 'timer reset')
    prove(s, z.And(timer, empty), z.And(next_empty, z.Not(published)), 'timer idle')
    s.add(z.Implies(timer, empty))
    # The reference retains the completed frame's alignment across stalls.
    s.add(endpoint.wire(0, 'enabled'), endpoint.wire(0, 'events') == events)
    previous = z.BitVec('previous_shift', 3)
    aligned = z.If(z.Extract(2, 2, events) == 1, endpoint.wire(0, 'active'),
                   z.If(published, endpoint.wire(0, 'pending'), previous))
    selected = z.Extract(20, 18, endpoint.wire(0, 'result'))

    def byte(i, raw, shift):
        s.add(fmt.wire(i, 'raw') == raw, fmt.wire(i, 'shift') == shift)
        for name in ('fmt', 'framing'):
            s.add(fmt.wire(i, name) == fmt.wire(0, name))
        return z.Extract(23, 16, fmt.wire(i, 'result'))

    reference = byte(0, old, previous)
    expected = byte(1, new, aligned)
    candidate = byte(2, pe.wire(0, 'capture_word'), selected)
    s.add(store.wire(0, 'enabled') == running, store.wire(0, 'events') == events,
          store.wire(0, 'data') == candidate)
    result = store.wire(0, 'result')
    prove(s, z.Not(running), z.And(result == 0, expected == 0), 'publication reset')
    for name, event in [('hold', z.Not(published)), ('normal', z.Extract(2, 2, events) == 1),
                        ('late', z.Extract(3, 3, events) == 1)]:
        prove(s, z.And(running, event, store.wire(0, 'current') == reference),
              result == expected, 'publication ' + name)
    print('PASS registered byte equals post-edge raw formatting for reset, hold, normal and late RX')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--yosys', default='yosys')
    with tempfile.TemporaryDirectory() as wd:
        check(parser.parse_args().yosys, wd)

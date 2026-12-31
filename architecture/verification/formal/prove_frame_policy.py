"""Frame admission and operand isolation on the generated serial datapath."""
import argparse
import tempfile

import z3 as z

from architecture.sequencer.registers import STATE
from architecture.verification.formal.prove_capture import rtl
from architecture.verification.formal.prove_state import prove
from architecture.verification.formal.prove_timer_substitution import INPUTS, OUTPUTS


def bit(word, n):
    return z.Extract(n, n, word) == 1


def check(yosys, wd):
    r = rtl(yosys, wd, 'temporal_pe', 'temporal_transition', f'serial_site {INPUTS} {OUTPUTS}')
    fifo = rtl(yosys, wd, 'temporal_array', 'temporal_reservation',
               'enabled defer clear commit held valid admit auto_commit last result')

    def pe(name):
        return r.wire(0, name)

    def port(name):
        return fifo.wire(0, name)

    def flag(name, state='current'):
        return bit(pe(state), STATE.offsets[name])

    s = z.Solver()
    s.add(pe('serial_site'), bit(pe('policy'), 8), r.wire(1, 'serial_site'))
    for key in INPUTS.split():
        if key != 'constants':
            s.add(pe(key) == r.wire(1, key))
    other = r.wire(1, 'constants')
    s.add(z.Extract(39, 0, pe('constants')) == z.Extract(39, 0, other))
    # Change all eight P2 high bits freely, with an unrelated frame operand.
    independent = z.And(z.UGE(pe('op'), 6), z.Extract(3, 2, pe('ins')) != 2,
                        pe('constants') != other)
    prove(s, independent, z.And([pe(k) == r.wire(1, k) for k in OUTPUTS.split()]),
          'P2 interval cannot change serial execution')

    s = z.Solver()
    s.add(pe('serial_site'), bit(pe('policy'), 9))
    frame = z.UGE(pe('op'), 6)
    running = z.And(pe('rst_n'), pe('run'), z.Not(pe('clear')))
    load = bit(pe('frame_events'), 0)
    occupied = z.Or(flag('late_end'), flag('active'), z.And(flag('rx_valid'), z.Not(pe('rx_ready'))))
    prove(s, occupied, z.Not(load), 'no admission over an outstanding frame')
    empty = z.And(z.Not(flag('rx_valid', 'next_state')), z.Not(flag('late_end', 'next_state')))
    prove(s, load, z.And(flag('active', 'next_state'), empty), 'reserve an empty result slot')
    busy = z.And(running, frame, flag('active'), z.Not(flag('rx_valid')), z.Not(flag('late_end')))
    prove(s, z.And(busy, z.Not(pe('last'))), z.And(flag('active', 'next_state'), empty),
          'retain slot across all intermediate beats and stalls')
    prove(s, z.And(busy, pe('last')), z.And(z.Not(flag('active', 'next_state')),
          z.Xor(flag('rx_valid', 'next_state'), flag('late_end', 'next_state'))),
          'exactly one normal or delayed completion')
    prove(s, z.And(running, flag('late_end'), z.Not(flag('rx_valid')), z.Not(flag('active'))),
          z.And(flag('rx_valid', 'next_state'), z.Not(flag('late_end', 'next_state'))),
          'publish a delayed result exactly once')

    s = z.Solver()
    visible, pop, held = [bit(port('result'), i) for i in range(3)]
    live = z.And(port('enabled'), z.Not(port('clear')))
    s.add(port('auto_commit'))
    prove(s, True, visible == z.And(port('valid'), z.Not(port('held'))), 'no duplicate admission')
    prove(s, True, pop == z.And(live, port('held'), port('last')), 'pop only on final symbol')
    prove(s, True, held == z.And(live, z.If(port('held'), z.Not(port('last')),
                                             z.And(port('valid'), port('admit')))),
          'reserve, retain, retire or cancel')
    print('PASS independent P2, receive slot ownership and frame-atomic TX consumption')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--yosys', default='yosys')
    with tempfile.TemporaryDirectory() as directory:
        check(parser.parse_args().yosys, directory)

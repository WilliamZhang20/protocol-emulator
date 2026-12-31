"""Compare the two roles at the generated transition boundary under the receive-idle invariant."""
import argparse
import tempfile

import z3 as z

from architecture.sequencer.isa import CLOCK, SHIFT, OPS, OP, START, STEP
from architecture.sequencer.registers import STATE
from architecture.verification.formal.prove_capture import rtl
from architecture.verification.formal.prove_state import prove

INPUTS = 'policy rst_n run parked code constants events clear din late_din sample param_we param_data tx_valid tx_data rx_ready current classes'
OUTPUTS = 'next_state capture_word tx_ready serial near_limit frame_events remaining final_high ins op dest tag arg launch_data launch step pred beat issue room advance last'


def check(yosys):
    with tempfile.TemporaryDirectory() as wd:
        r = rtl(yosys, wd, 'temporal_pe', 'temporal_transition',
                f'serial_site {INPUTS} {OUTPUTS}')

    def serial(name):
        return r.wire(0, name)

    def timer(name):
        return r.wire(1, name)

    s = z.Solver()
    s.add(serial('serial_site'), z.Not(timer('serial_site')))
    for name in INPUTS.split():
        s.add(serial(name) == timer(name))
    # A timing-only program starts with an empty receiver and cannot fill it.
    def idle(state):
        fields = ('rx_data', 'rx_valid', 'fault', 'late_end')
        return z.And([z.Extract(STATE.offsets[k] + STATE.widths[k] - 1,
                                STATE.offsets[k], state) == 0 for k in fields])

    for side in (serial, timer):
        prove(s, z.Not(side('rst_n')), idle(side('next_state')), 'reset receiver')
        prove(s, z.And(idle(side('current')), z.ULT(side('op'), SHIFT)),
              idle(side('next_state')), 'timing preserves empty receiver')
    s.add(idle(serial('current')), serial('classes') & 2 == 0)
    same = z.And([serial(k) == timer(k) for k in OUTPUTS.split()])
    for op in range(SHIFT):
        allowed = serial('op') == op
        if op == CLOCK:
            allowed = z.And(allowed, z.Not(timer('sample')))
        prove(s, allowed, same, OPS[op])

    correction_witness(r)
    print('PASS shared timer rows preserve all outputs and state. CLOCK correction can diverge.')


def correction_witness(r):
    # Reset, launch a four-cycle clock, correct once, then observe the output.
    code = (CLOCK << OP.start) | (1 << START.start) | (1 << STEP.start)
    constants = 4 | (8 << 16) | (1 << 32)
    s = z.Solver()
    for cycle in range(4):
        for role in range(2):
            index = 2 * cycle + role
            inputs = dict(serial_site=bool(role), rst_n=cycle != 0, run=cycle != 0,
                          code=code, constants=constants, sample=cycle == 2,
                          classes=0, policy=0, events=0, param_data=0, tx_data=0)
            for name in ('serial_site ' + INPUTS).split():
                if name != 'current':
                    s.add(r.wire(index, name) == inputs.get(name, False))
            if cycle:
                s.add(r.wire(index, 'current') == r.wire(index - 2, 'next_state'))
    # The level register drives the timer output on the following cycle.
    def level(i):
        bit = STATE.offsets['level']
        return z.Extract(bit, bit, r.wire(i, 'next_state'))

    prove(s, True, z.And(level(6) == 1, level(7) == 0), 'CLOCK correction')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--yosys', default='yosys')
    check(parser.parse_args().yosys)

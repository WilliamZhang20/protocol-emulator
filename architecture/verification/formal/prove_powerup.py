"""Require known results with arbitrary 0, 1 or X inputs at reset boundaries."""
import subprocess


def prove_powerup(yosys):
    def check(file, top, properties):
        commands = [f'read_verilog -nosynthesis -sv src/{file}.v', f'prep -top {top}']
        for given, signal in properties:
            # Plain -prove rejects X. A wildcard comparison would hide the bug.
            commands.append(f'sat -verify -enable_undef {given} -prove {signal} 0')
        subprocess.run([yosys, '-q', '-p', '; '.join(commands)], check=True)
        print('PASS X-aware reset', top)

    check('project', 'temporal_resetcontrol', [
        ('-set rst_n 0', 'result'),
        ('-set ena 0', 'result'),
        ('-set released 0', 'result[1]'),
    ])
    check('project', 'temporal_chippads', [('-set active 0', 'result[31:8]')])
    # The low 96 next-state bits are execution state. The parameter register
    # loads configuration and serial_q samples the old line on this edge.
    check('temporal_pe', 'temporal_transition', [
        ('-set rst_n 0', 'next_state[95:0]'),
        ('-set rst_n 0 -set-all-undef current -set-all-undef code '
         '-set-all-undef constants -set-all-undef classes', 'next_state[95:0]'),
        ('-set run 0', 'next_state[62:58]'),
        ('-set rst_n 0', 'tx_ready'),
    ])
    # Empty queues may keep stale payloads. Check their validity and ownership.
    check('temporal_soc', 'temporal_publishbyte', [
        ('-set enabled 0 -set-all-undef current -set-all-undef data -set-all-undef events', 'result')])
    check('temporal_soc', 'temporal_endpoint', [('-set enabled 0', 'result')])
    check('temporal_soc', 'temporal_queue', [('-set reset 1', 'result[29:0]')])
    check('temporal_soc', 'temporal_reader_events', [('-set run 0', 'result[3:0]')])
    check('temporal_soc', 'temporal_ownership', [('-set enabled 0', 'result[2:1]')])
    check('temporal_array', 'temporal_reservation', [
        ('-set enabled 0 -set-all-undef held', 'result[2]'),
        ('-set enabled 0 -set admit 0', 'result[1]'),
        ('-set clear 1', 'result[2]'),
    ])
    check('temporal_array', 'temporal_pagefence', [('-set run 0', 'result[3:0]')])
    check('temporal_array', 'temporal_feedback', [('-set enabled 0', 'result[4:1]')])
    for role in ('reader', 'writer'):
        check('stream_' + role, 'temporal_' + role + '_channel', [
            ('-set rst_n 0', 'result[31:0]'),
            ('-set enable 0', 'result[34:32]'),
        ])
    check('temporal_fcs', 'temporal_checksum', [
        ('-set enabled 0', 'result[43:40]'),
        ('-set enabled 0', 'result[52:49]'),
        ('-set enabled 0', 'result[67:61]'),
        ('-set enabled 0', 'result[70:69]'),
        ('-set enabled 0', 'result[72]'),
    ])

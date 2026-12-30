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
        ('-set rst_n 0', 'result[95:0]'),
        ('-set rst_n 0 -set-all-undef current -set-all-undef code '
         '-set-all-undef constants -set-all-undef classes', 'result[95:0]'),
        ('-set run 0', 'result[62:58]'),
        ('-set rst_n 0', 'result[113]'),
    ])

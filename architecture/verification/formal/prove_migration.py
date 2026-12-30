"""One-clock SAT comparison against the pre-migration commit (requires git history).

Expose each state register, drive both designs from the same arbitrary Q,
and compare all outputs and captured D values on the next sample. Child
blocks checked separately are cut at their ports, including their inputs.
"""
import argparse
from pathlib import Path
import subprocess
import tempfile

from architecture.verification.formal.prove_host import compare_host

BASELINE = 'f8994dcf53503a151111782064ab2e3de0cfb2e6'
MIGRATED = '3706472195308121e215b2c5f99e99a324b4bbec'
# top, files, child boundaries
CASES = [
    ('host_interface', 'host_interface grid12_loader', ''),
    ('config_store', 'config_store config_latch', ''),
    ('stream_reader', 'stream_reader', ''),
    ('stream_writer', 'stream_writer', ''),
    ('page_rx', 'page_rx', ''),
    ('packet_policy', 'packet_policy', ''),
    ('temporal_fcs', 'temporal_fcs', ''),
    ('temporal_packets', 'temporal_soc', ''),
    ('temporal_memory', 'temporal_memory stream_reader stream_writer stream_bank',
     'stream_bank stream_reader stream_writer'),
    ('edge_io', 'edge_io io_pe', 'io_pe'),
    ('temporal_array', 'temporal_array config_block tile_logic cell_config logic_pe '
     'temporal_grid temporal_pe sink_mux fabric_tap', 'config_block logic_pe cell_config temporal_grid temporal_pe'),
    ('temporal_soc', 'temporal_soc temporal_memory temporal_array temporal_pe temporal_fcs '
     'packet_policy edge_io config_block page_rx', 'config_block temporal_array edge_io '
     'temporal_memory page_rx packet_policy temporal_fcs temporal_packets'),
]


def compare(yosys, reference, candidate, top, files, cuts, params=''):
    script = []
    for side, folder in [('gold', reference), ('gate', candidate)]:
        paths = ' '.join(f'"{folder}/{name}.v"' for name in files.split())
        script.append(f'read_verilog -nosynthesis -sv -DGRID12 -DLUT_CASCADE {paths}')
        if params:
            script.append(f'chparam -set {params} {top}')
        script += [f'hierarchy -top {top}', 'proc', 'memory_map']
        if cuts:
            script.append('blackbox ' + ' '.join(f'*{n}*' for n in cuts.split()))
        script.append('flatten')
        if top in ('stream_reader', 'stream_writer'):
            # Fold depth-specific constants before matching live register bits.
            script.append('opt_expr; opt_clean; opt_expr; opt_clean')
        if cuts:
            script.append('expose -evert ' + ' '.join(f't:*{n}*' for n in cuts.split()))
        script += ['expose -cut -dff w:*', f'rename {top} {side}', f'design -stash {side}']
    script += ['design -copy-from gold gold', 'design -copy-from gate gate',
               'miter -equiv -flatten gold gate mit', 'hierarchy -top mit', 'opt_clean',
               'sat -verify -seq 2 -prove-skip 1 -prove trigger 0']
    subprocess.run([yosys, '-q', '-p', '; '.join(script)], check=True)
    print('PASS', top, params, flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--yosys', default='yosys')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--controllers-from', metavar='COMMIT',
                      help='compare host, CRC and DMA controllers only')
    mode.add_argument('--registers-from', type=Path, metavar='DIR',
                      help='compare PE and controller register boundaries with a saved src directory')
    args = parser.parse_args()
    cases = CASES
    if args.controllers_from or args.registers_from:
        controllers = {'host_interface', 'temporal_fcs', 'stream_reader', 'stream_writer'}
        cases = [case for case in CASES if case[0] in controllers]
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        names = {n for _, files, _ in cases for n in files.split()}
        if args.controllers_from or args.registers_from:
            if args.registers_from:
                root = args.registers_from
                compare(args.yosys, root, Path('src'), 'logic_pe', 'logic_pe', '')
                for role in (0, 1):
                    compare(args.yosys, root, Path('src'), 'temporal_pe', 'temporal_pe config_block',
                            'config_block', f'ROLE {role}')
            else:
                extract(root, args.controllers_from, names)
            for top, files, cuts in cases:
                if top == 'host_interface':
                    compare_host(args.yosys, root, Path('src'))
                    continue
                compare(args.yosys, root, Path('src'), top, files, cuts)
                if top in ('stream_reader', 'stream_writer'):
                    for depth in (1, 3, 4, 8):
                        compare(args.yosys, root, Path('src'), top, files, cuts, f'DEPTH {depth}')
            return

        migrated = root / 'migrated'
        migrated.mkdir()
        extract(root, BASELINE, names)
        extract(migrated, MIGRATED, names)
        for role in range(3):
            compare(args.yosys, root, migrated, 'temporal_pe', 'temporal_pe config_block',
                    'config_block', f'ROLE {role}')
        for top, files, cuts in cases:
            compare(args.yosys, root, migrated, top, files, cuts,
                    'UNITS 4' if top == 'edge_io' else '')


def extract(folder, commit, names):
    for name in sorted(names):
        old = 'mesh' if commit == BASELINE and name == 'packet_policy' else name
        source = subprocess.check_output(['git', 'show', f'{commit}:src/{old}.v'])
        (folder / f'{name}.v').write_bytes(source)


if __name__ == '__main__':
    main()

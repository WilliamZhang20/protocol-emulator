"""Isolated, flattened cell areas. No placement, clock tree or external wires."""
from pathlib import Path
from itertools import product
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SRC = ROOT / 'src'


def measure(top, files, parameter=''):
    lib = Path(sys.argv[1]).resolve()
    script = f"""
        read_liberty -lib -ignore_miss_func {lib}
        read_verilog -sv -DSYNTHESIS -DLUT_CASCADE -DCOMPACT_LOGIC {files}
        {f'chparam -set {parameter} {top}' if parameter else ''}
        hierarchy -check -top {top}
        synth -flatten -top {top} -noabc
        dfflibmap -liberty {lib}
        abc -liberty {lib}
        stat -liberty {lib}
    """
    log = subprocess.check_output([ROOT / '.tools/oss-cad-suite/bin/yosys', '-p', script],
                                  cwd=SRC, text=True)
    area = re.findall(r'Chip area for module .*?: ([\d.]+)', log)[-1]
    print(top, parameter, area, flush=True)


def tile(kind, parameter, variant=None):
    top = 'tile_' + kind
    source = (SRC / (top + '.v')).read_text()
    # Same 24 connected sources for all boundary tiles.
    source = source.replace('.narrow(narrow)', ".narrow(1'b1)")
    source = source.replace('.source(source)', ".source({36'b0,source[23:0]})")
    core = (SRC / (kind + '_pe.v')).read_text()
    for old, new in variant or ():
        assert core.count(old) == 1
        core = core.replace(old, new)
    with tempfile.NamedTemporaryFile(mode='w', suffix='.v') as tmp:
        tmp.write(core + '\n' + source)
        tmp.flush()
        common = 'cell_config.v config_latch.v config_bank.v sink_mux.v fabric_tap.v'
        measure(top, f'{common} {tmp.name}', parameter)


if __name__ == '__main__':
    measure('replay', f'stream_reader.v tile_shifter.v {HERE}/reply.sv')
    measure('reply', f'stream_reader.v tile_shifter.v {HERE}/reply.sv')
    for mode in range(3):
        tile('timer', f'RESYNC {mode}')
    for byte in (1, 0):
        tile('shifter', f'BYTE_ONLY {byte}')
    fixed_enable = ("cfg[248] ? in[7:6] : in[5:4]", "in[5:4]")
    fixed_output = ("PAIRED_LUTS && cfg[244+k] ? q[(k+1)%4] : q[k]", "q[k]")
    for name, disabled in [('original', [fixed_enable, fixed_output]),
                           ('alternate enables', [fixed_output]),
                           ('adjacent outputs', [fixed_enable]), ('both', [])]:
        print(name)
        tile('logic', 'PAIRED_LUTS 1', disabled)

    # Count unordered, simultaneously observable sets at fixed LUT placement.
    for choices in (2, 3):
        pins = [(k, k + 4, (k + 1) % 4)[:choices] for k in range(4)]
        sets = {frozenset(p) for p in product(*pins) if len(set(p)) == 4}
        print(choices, 'choices per pin:', len(sets), 'distinct four-register sets')

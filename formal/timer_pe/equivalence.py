"""Prove reset and induction for the complete 16-bit state and every output."""
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def compare(yosys, live, cap):
    # The current configuration is arbitrary on each cycle. Map unsupported
    # mode words to a legal mode on both sides, leaving every legal word fixed.
    allowed = ["raw_mode[2:0] == 3 ? 16'd0 : raw_mode",
               "raw_mode[2:0] == 3 ? {8'b0, raw_mode[7:0]} : raw_mode",
               "raw_mode"][cap]
    with tempfile.TemporaryDirectory(dir=ROOT) as directory:
        for name, path in (('gold', 'formal/timer_pe/original.v.ref'),
                           ('gate', 'src/timer_pe.v')):
            source = (ROOT / path).read_text()
            for anchor in ('module timer_pe', '[15:0]  mode,', 'assign f_state ='):
                if source.count(anchor) != 1:
                    raise ValueError(f'{path}: invalid proof anchor {anchor}')
            source = source.replace('module timer_pe', 'module ' + name, 1)
            source = source.replace('[15:0]  mode,', '[15:0]  raw_mode,', 1)
            pos = source.index(');', source.index('module ' + name)) + 2
            source = source[:pos] + f'\n  wire [15:0] mode = {allowed};\n' + source[pos:]
            (Path(directory) / (name + '.v')).write_text(source)
        # FORMAL exposes the internal state, including the live-write shadow.
        # At t=1 assume equal state or force reset. At t=2 compare all bits.
        script = f"""
read_verilog -formal gold.v gate.v
chparam -set LIVE {live} gold
chparam -set LIVE {live} -set RESYNC {cap} gate
proc
flatten gold gate
opt_clean
miter -equiv -flatten gold gate miter
hierarchy -top miter
opt_clean
sat -seq 2 -set-at 1 in_rst_n 0 -prove-skip 1 -prove trigger 0 -verify
sat -seq 2 -set-at 1 trigger 0 -prove-skip 1 -prove trigger 0 -verify
"""
        print(f'LIVE={live}, RESYNC={cap}', flush=True)
        subprocess.run([yosys, '-p', script], cwd=directory, check=True)


if __name__ == '__main__':
    exe = str(Path(sys.argv[1]).resolve()) if '/' in sys.argv[1] else sys.argv[1]
    for capability in (2, 1, 0):
        for shadow in (0, 1):
            compare(exe, shadow, capability)

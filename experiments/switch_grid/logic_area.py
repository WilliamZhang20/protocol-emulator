"""Isolated switch-grid logic tile area sweep. Arguments: yosys liberty."""
from pathlib import Path
import tempfile, sys, subprocess, re

src = Path(__file__).resolve().parents[2] / 'src'


def measure(luts, states, sources, override=None):
    core = (src/'logic_pe.v').read_text().replace('k < 8;', f'k < {luts};')
    if luts < 8:
        core = core.replace(', q, in', ", " + str(8-luts) + "'b0, q[" + str(luts-1) + ":0], in")
    if states == 0:
        core = core.split('// Control actor.')[0] + 'assign loc = q[3:0];\nendmodule\n'
    if states == 2:
        core = core.replace('reg  [1:0]  state;', 'reg state;').replace('rows[5:4]', 'rows[4]').replace('rows[11:10]', 'rows[10]')
    if override is not None:
        core = override
    tile = (src/'tile_logic.v').read_text().replace('.narrow(narrow)', ".narrow(1'b1)")
    tile = tile.replace('.source(source)', ".source({" + str(60-sources) + "'b0, source[" + str(sources-1) + ":0]})")
    with tempfile.TemporaryDirectory(dir='.') as tmp:
        v = Path(tmp).resolve()/'test.v'
        v.write_text(core + tile)
        files = ' '.join(str(src/f'{n}.v') for n in ['fabric_tap','sink_mux','cell_config','config_latch'])
        script = (f'read_liberty -lib -ignore_miss_func {lib}; read_verilog -DSYNTHESIS {files} {v}; '
                  f'synth -flatten -top tile_logic -noabc; dfflibmap -liberty {lib}; '
                  f'abc -liberty {lib}; stat -liberty {lib}')
        log = subprocess.check_output([yosys, '-p', script], text=True)
        return float(re.findall(r'Chip area for module .*?: ([\d.]+)', log)[-1])


if __name__ == '__main__':
    yosys, lib = sys.argv[1:]
    for l, s in [(8,4),(8,0),(8,2),(7,4),(6,4),(4,4),(6,2)]:
        corner, edge = [measure(l,s,n) for n in (18,24)]
        if (l,s) == (8,4):
            base = corner + edge*2
        print(l,s,round(corner),round(edge),round(base-corner-edge*2),flush=True)

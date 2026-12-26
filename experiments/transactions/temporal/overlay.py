"""Generate an isolated differential chip using real host configuration writes."""
import sys
from pathlib import Path
import shutil
from program import Step, assemble, timer

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0,str(HERE.parent/'sequencer'))
from uniform import replace
from fusion import SITES, convert


def encode(v, _=None):
    def insert(c, byte, value, width):
        nonlocal v
        off=512*c+8*byte
        if v>>off & ((1<<width)-1):
            raise ValueError(f'occupied field {c} byte {byte}')
        v |= value<<off
    for c in SITES['timer']:
        fields=[v>>(512*c+368+16*i)&65535 for i in range(4)]
        ops=timer(*fields)
        if ops:
            words=assemble('T',2,['start','edge'],ops)
            insert(c,54,sum(w<<(24*i) for i,w in enumerate(words)),48)
            insert(c,60,1,8)
    for c in SITES['shifter']:
        fields=[v>>(512*c+368+16*i)&65535 for i in range(7)]
        # Static unframed, unconditional advance. Only replace busy and stop.
        if fields[0]<16 and fields[1:]==[2,1,0,0,0,0] and (
                v>>(512*c+197)&31)==1:
            word,=assemble('F',1,['start'],[Step('delay','DELAY','start')])
            insert(c,20,word,24)
            insert(c,23,1,8)
    return v


def prepare(out, inputs):
    out=out.resolve()
    if ROOT/'build' not in out.parents:
        raise ValueError('use a fresh build directory')
    out.mkdir()
    shutil.copytree(ROOT/'src',out/'src',ignore=shutil.ignore_patterns('runs'))
    (out/'.venv').symlink_to(ROOT/'.venv')
    for name in ('test/Makefile','test/tb.v','test/models','test/cocotb_tests','test/peers','tools/precommit_sim.py'):
        src=ROOT/name
        (out/name).parent.mkdir(exist_ok=True)
        (shutil.copytree if src.is_dir() else shutil.copy)(src,out/name)
    for file,adapter,assignment in (
        ('tile_timer','timer',"  assign locals = pe_cfg[34] ? {2'b0, tick, level} : {fall, rise, level, tick};"),
        ('tile_shifter','delay','  assign locals = {active, out, pulse_q};')):
        rtl=out/f'src/{file}.v'
        rtl.write_text(replace(rtl.read_text(),assignment,(HERE/f'{adapter}_overlay.vh').read_text()))
    with (out/'src/tile_timer.v').open('a') as f:
        f.write('\n'+(HERE/'phase_pe.sv').read_text())
    for directory in inputs:
        convert(directory,out/directory.name,'phase',encode=encode)


if __name__=='__main__':
    prepare(Path(sys.argv[1]),list(map(Path,sys.argv[2:])))

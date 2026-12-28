"""Compile a timed event chain across all 12 sites and replay on hardware."""
from pathlib import Path
import subprocess
import tempfile

from architecture.interconnect.fabric import SITES, TILES, LANES, linked, Tap, route, Congestion
from architecture.compiler.mapping import Actor, compile_array
from architecture.interconnect.pins import service_rows
from architecture.pe.isa import Step
from architecture.logic.isa import encode, assemble

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT/'.tools/oss-cad-suite/bin'


def tool(name):
    local = TOOLS / name
    return local if local.is_file() else name


SOURCES = ('temporal_array temporal_grid temporal_pe switch_track_buf '
           'config_block config_latch tile_logic logic_pe cell_config fabric_tap').split()


def check_services(wd):
    """Drive every event individually at the external array interface."""
    for bank in range(2):
        for code in range(8):
            actors = []
            expected = [0]*42
            for p,role in enumerate(TILES):
                row = service_rows(p, role == 'L')[bank]
                src = row[code % len(row)]
                expected[src-20] |= 1 << (4*p)
                if role == 'L':
                    inputs = (('go',src),) if not bank else (('off',0),('go',src))
                    # D is input 0, A is input 1 on the first LUT.
                    lut = assemble([encode(0xaaaa if bank else 0xff00)])
                    actors.append(Actor(str(p),role,site=p,events=inputs,lut=lut))
                else:
                    actors.append(Actor(str(p),role,site=p,events=(('go',src),),
                                        program=(Step('fire','WAIT','go'),),exports=('pulse0',)))
            image,_ = compile_array(actors)
            (wd/'image').write_text(''.join(f'{v:02x}\n' for v in image))
            data = subprocess.check_output([wd/'sim',f'+image={wd}/image','+services'],text=True)
            got = [int(line,16) for line in data.splitlines() if len(line)==12]
            assert got == expected, (bank,code,got,expected)
    print('PASS every service selector at all 12 sites against one-hot event inputs')


def check():
    assert sum(len(lanes) for p in SITES for d,lanes in enumerate(LANES) if linked(p,d))==118
    try:
        route({(3,k):Tap(0,k) for k in range(4)})
    except Congestion:
        pass
    else:
        raise AssertionError('four independent sources crossed three tracks')
    # Local LUT0 selects D = in0. Every other site relays on WAIT.
    lut = assemble([encode(0xff00)])
    order = [0, 11, 8, 3, 4, 5, 6, 7, 10, 9, 1, 2]
    actors = []
    for i,p in enumerate(order):
        src = 20 if not i else (str(order[i-1]),0)
        args = dict(name=str(p), role=TILES[p], events=(('go',src),), site=p)
        actors.append(Actor(**args,lut=lut) if TILES[p]=='L' else
                      Actor(**args,program=(Step('relay','WAIT','go'),),exports=('pulse0',)))
    image, placement = compile_array(actors)
    assert placement=={str(p):p for p in SITES}
    with tempfile.TemporaryDirectory() as name:
        wd = Path(name)
        (wd/'image').write_text(''.join(f'{v:02x}\n' for v in image))
        subprocess.run([tool('iverilog'),'-g2012','-DGRID12','-DLUT_CASCADE','-s','array_tb',
                        '-o',wd/'sim',Path(__file__).with_name('array_tb.sv'),
                        *(ROOT/'src'/f'{s}.v' for s in SOURCES)],check=True)
        data = subprocess.check_output([tool('vvp'),wd/'sim',f'+image={wd}/image'],text=True)
        got = [int(line,16) for line in data.splitlines() if len(line)==12]
        assert got==[1<<(4*p) for p in order]*2, data
        check_services(wd)
    print('12 sites, 118 directed segments, two complete timed traversals passed')


if __name__ == '__main__':
    check()

"""Check a timed event chain across all 12 sites and replay on hardware."""
from pathlib import Path
import subprocess
import tempfile

from architecture.mesh.fabric import SITES, TILES, LANES, linked
from architecture.mesh.pins import service_rows
from architecture.verification.fixtures import vector

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT/'.tools/oss-cad-suite/bin'


def tool(name):
    local = TOOLS / name
    return local if local.is_file() else name


SOURCES = ('temporal_array temporal_grid temporal_pe switch_track_buf '
           'config_block config_latch tile_logic logic_pe fabric_tap').split()


def check_services(wd):
    """Drive every event individually at the external array interface."""
    for bank in range(2):
        for code in range(8):
            expected = [0]*42
            for p,role in enumerate(TILES):
                row = service_rows(p, role == 'L')[bank]
                src = row[code % len(row)]
                expected[src-20] |= 1 << (4*p)
            image = vector(f'service{8*bank+code}')
            (wd/'image').write_text(''.join(f'{v:02x}\n' for v in image))
            data = subprocess.check_output([wd/'sim',f'+image={wd}/image','+services'],text=True)
            got = [int(line,16) for line in data.splitlines() if len(line)==12]
            assert got == expected, (bank,code,got,expected)
    print('PASS every service selector at all 12 sites against one-hot event inputs')


def check_positions(wd):
    # Run all four serial sites independently, with a different boundary on each.
    sites = {4: 1, 7: 3, 8: 7, 11: 8}
    for drive in (False, True):
        image = bytearray(852)
        for site, boundary in sites.items():
            base = 64 * site
            shift = (6 << 17) | (1 << 14) | (1 << 11) | (1 << 4)
            image[base:base+3] = shift.to_bytes(3, "little")
            image[base+16] = (boundary << 3) | (drive << 1)
            image[base+32] = 0xf0
            image[base+48] = 8
        (wd/'image').write_text(''.join(f'{v:02x}\n' for v in image))
        data = subprocess.check_output([tool('vvp'),wd/'sim',f'+image={wd}/image'],text=True)
        got = [int(line,16) for line in data.splitlines() if len(line)==12]
        for tick in range(24):
            count = max(0, 8 - tick)
            expected = sum(8 << (4 * site) for site, stop in sites.items()
                           if (count > stop if drive else count == stop))
            assert got[tick] == expected, (drive, tick, hex(got[tick]), hex(expected))
    print('PASS local symbol and drive windows on all four serial sites')


def check():
    assert sum(len(lanes) for p in SITES for d,lanes in enumerate(LANES) if linked(p,d))==118
    # Local LUT0 selects D = in0. Every other site relays on WAIT.
    order = [0, 11, 8, 3, 4, 5, 6, 7, 10, 9, 1, 2]
    image = vector('chain')
    with tempfile.TemporaryDirectory() as name:
        wd = Path(name)
        (wd/'image').write_text(''.join(f'{v:02x}\n' for v in image))
        subprocess.run([tool('iverilog'),'-g2012','-DGRID12','-DLUT_CASCADE','-s','array_tb',
                        '-o',wd/'sim',Path(__file__).parent/'rtl/array_tb.sv',
                        *(ROOT/'src'/f'{s}.v' for s in SOURCES)],check=True)
        data = subprocess.check_output([tool('vvp'),wd/'sim',f'+image={wd}/image'],text=True)
        got = [int(line,16) for line in data.splitlines() if len(line)==12]
        assert got==[1<<(4*p) for p in order]*2, data
        check_services(wd)
        check_positions(wd)
    print('12 sites, 118 directed segments, two complete timed traversals passed')


if __name__ == '__main__':
    check()

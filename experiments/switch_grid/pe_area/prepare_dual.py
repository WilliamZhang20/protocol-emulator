"""Stage the five-shifter dual CRC32 chip and its pin test harness."""
from pathlib import Path
import shutil
import subprocess
import sys

import mixed_shifters as mixed
from channel_crc import channel
from dual_crc import dual
from edge_study import masks, ROOT


def prepare(work):
    here = Path(__file__).resolve().parent
    work.mkdir(parents=True, exist_ok=True)
    src = work / 'src'
    test = work / 'test'
    shutil.copytree(ROOT / 'src', src)
    test.mkdir()
    for name in ('cocotb_tests', 'models', 'peers'):
        shutil.copytree(ROOT / 'test' / name, test / name, ignore=shutil.ignore_patterns('__pycache__'))
    for name in ('Makefile', 'tb.v'):
        shutil.copy(ROOT / 'test' / name, test)
    mixed.WORK = work
    mixed.MASKS.update(masks('byte'))
    mixed.generate()
    for name in ('tile_shifter.v', 'shifter_pe.v'):
        shutil.copy(work / 'mixed' / name, src)
    mesh = channel((work / 'mixed/mesh.v').read_text())
    (src / 'mesh.v').write_text(dual(mesh, 32))
    shutil.copy(here / 'crc_aux.v', src)
    shutil.copy(here / 'usb_crc_pins.py', test)
    makefile = test / 'Makefile'
    makefile.write_text(mixed.change(makefile.read_text(), 'crc_pe.v ', 'crc_pe.v crc_aux.v '))
    patch = (here / 'channel_test.patch').read_text()
    subprocess.run(['patch', '-s', '-p1'], cwd=work, input=patch, text=True, check=True)


if __name__ == '__main__':
    prepare(Path(sys.argv[1]).resolve())

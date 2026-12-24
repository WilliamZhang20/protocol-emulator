"""Stage an isolated copy of the production chip for compiler pin tests."""
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[3]


def prepare(work):
    work.mkdir(parents=True, exist_ok=True)
    shutil.copytree(ROOT/'src', work/'src')
    test = work/'test'
    test.mkdir()
    for name in ('cocotb_tests', 'models', 'peers'):
        shutil.copytree(ROOT/'test'/name, test/name, ignore=shutil.ignore_patterns('__pycache__'))
    for name in ('Makefile', 'tb.v'):
        shutil.copy(ROOT/'test'/name, test)
    shutil.copy(Path(__file__).with_name('usb_crc_pins.py'), test)


if __name__ == '__main__':
    prepare(Path(sys.argv[1]).resolve())

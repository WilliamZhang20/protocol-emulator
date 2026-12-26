"""Generate OpenSTA case constraints from the candidate's own synthesized netlist."""
import argparse
import sys
from pathlib import Path

from study import ROOT, read

sys.path.insert(0, str(ROOT / 'tools/sta'))
from config_case import find_latches, tcl_name


def generate(package, netlist, dest):
    contract = (package / 'CONTRACT').read_text().strip()
    images = sorted(package.glob('compiled*/*.hex'))
    if len(images) != 84 or any(not p.name.endswith(f'.{contract}.hex') for p in images):
        raise ValueError('expected 84 images with the packaged contract')
    latches = find_latches(netlist.read_text())
    if len(latches) < 2600:
        raise ValueError('incomplete GRID15 latch map')
    dest.mkdir()
    for path in images:
        image = read(path)
        target = dest / f'{path.parent.name}-{path.stem}.tcl'
        target.write_text(''.join(
            f'set_case_analysis {(image >> index) & 1} [get_pins {{{tcl_name(name)}/Q}}]\n'
            for name, index in latches.items()
        ))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package', type=Path)
    parser.add_argument('netlist', type=Path)
    parser.add_argument('dest', type=Path, nargs='?', default=Path('cases'))
    generate(**vars(parser.parse_args()))

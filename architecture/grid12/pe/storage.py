"""Price a shared instruction store using IHP macro footprints and local latch counts."""
import argparse
from pathlib import Path
import re

from peak import family
from architecture.grid12.pe.control import phase_control
from architecture.grid12.interconnect.fabric import TILES
from architecture.grid12.pe.isa import DEPTH, WIDTH, Step, assemble


def read_demand():
    """One legal simultaneous transition to a different row in every store."""
    f = family.PyFamily()
    decoder = phase_control(f)()
    requests = set()
    for site, kind in enumerate(TILES):
        if kind == 'L':
            continue
        program = (Step('start', 'WAIT', 'trigger', pred='branch', yes='a', no='b'),
                   Step('a', 'WAIT', yes='start'), Step('b', 'WAIT', yes='start'))
        image = assemble(kind, ['trigger', 'branch'], program)
        word = int.from_bytes(image, 'little') & ((1 << WIDTH) - 1)
        decoded = int(decoder(f.BitVector[WIDTH](word), f.BitVector[6](1 | ((site & 1) << 1))))
        assert decoded & 1
        target = (decoded >> 3) & 3
        assert target == (1 if site & 1 else 2)
        requests.add((site, target))
    return len(requests)


def report(lefs, liberty, mapped):
    ports = read_demand()
    bits = DEPTH * (WIDTH * ports - TILES.count('S'))
    count = sum('sg13cmos5l_dlhrq_1 ' in line and '.instructions.' in line
                for line in mapped.read_text().splitlines())
    assert count == bits, (count, bits)
    cell = liberty.read_text().split('cell (sg13cmos5l_dlhrq_1)', 1)[1]
    area = float(re.search(r'area\s*:\s*([\d.]+)', cell)[1])
    print(f'{ports} independent requests, {bits} latches, {bits * area:.1f} um2')
    print('Macro, footprint (um2), best cycles for one 20-bit row per site')
    for lef in sorted(lefs.glob('RM_IHPSG13_*P_*x*.lef')):
        match = re.search(r'_(\d+)P_(\d+)x(\d+)_', lef.name)
        if not match:
            continue
        n, depth, width = map(int, match.groups())
        if depth > 256 or width * depth < bits:
            continue
        size = re.search(r'SIZE\s+([\d.]+)\s+BY\s+([\d.]+)', lef.read_text())
        footprint = float(size[1]) * float(size[2])
        # Optimistic: both ports can read, no host traffic, no decoding cost.
        # One independently addressed row per PE, split across words if narrow.
        words = ports * ((WIDTH + width - 1) // width)
        print(f'{lef.stem}, {footprint:.1f}, {(words + n - 1) // n}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('lefs', 'liberty', 'mapped'):
        parser.add_argument(name, type=Path)
    report(**vars(parser.parse_args()))

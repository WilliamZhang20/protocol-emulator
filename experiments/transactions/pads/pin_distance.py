"""Report placement relative to the actual Tiny Tapeout signal-pin bounding box."""
import re
from pathlib import Path
from statistics import median
import sys


def measure(path):
    text = path.read_text().replace('\\', '')
    units = int(re.search(r'UNITS DISTANCE MICRONS (\d+)', text)[1])
    pins = re.findall(r' - (\S+) \+ NET [^\n]*SIGNAL\n.*\n.*\n.*PLACED \( (\d+) (\d+)', text)
    if len(pins) != 43:
        raise ValueError('expected 43 Tiny Tapeout signal pins')
    xs = [int(x) for _, x, _ in pins]
    lo, hi = min(xs), max(xs)
    y, = {int(y) for _, _, y in pins}
    cells = {name: (int(x), int(y)) for name, x, y in re.findall(
        r' - (\S+) \S+ \+ (?:PLACED|FIXED) \( (\d+) (\d+) \)', text)}
    print(path, 'pin span', lo/units, hi/units, 'y', y/units)
    for name, pattern, count in (
        ('synchronizer', r'edge_\.unit\[\d\]\.core\.meta\[\d\]', 8),
        ('event', r'local_tap_\[(?:6\d|7[01])\]\.tap\.a', 12),
    ):
        drivers = re.findall(r' - fabric\.fabric\.'+pattern+r' .*?\( (\S+) Q \)', text)
        if len(drivers) != count:
            raise ValueError(f'found {len(drivers)} of {count} {name} flops')
        distances = [max(0, lo-x, x-hi)+abs(y-cy) for x, cy in map(cells.get, drivers)]
        print(name, 'median/max Manhattan distance to pin span (um)',
              median(distances)/units, max(distances)/units)


if __name__ == '__main__':
    for arg in sys.argv[1:]:
        measure(Path(arg))

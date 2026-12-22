"""Compare GRID15 track output trees on matched placement-stage DEFs.

Use instance origins to approximate half-perimeter wire length. Follow
inserted non-inverting buffers up to the first logic sinks. This excludes
the input selector, metal detours, and sink-internal wiring.
"""
from pathlib import Path
import sys
from statistics import mean
from measure import read_def


def measure(path):
    _, cells, nets = read_def(path)
    driven = {drivers[0]: pins for _, pins, drivers in nets if len(drivers) == 1}
    roots = [name for name in cells if name.endswith('.tb.switch_track_cell')]
    if len(roots) != 152:
        raise ValueError(f'{path}: expected 152 GRID15 tracks, found {len(roots)}')
    lengths = []
    for root in roots:
        pending = [root]
        visited = set()
        length = 0
        while pending:
            driver = pending.pop()
            if driver in visited:
                raise ValueError(f'cycle at {driver}')
            visited.add(driver)
            pins = driven[driver]
            x, y = zip(*(cells[p][1:] for p in pins))
            length += max(x) - min(x) + max(y) - min(y)
            pending.extend(p for p in pins if p != driver and
                           cells[p][0].startswith('sg13cmos5l_buf_'))
        lengths.append(length)
    return mean(lengths), sorted(lengths)[int(0.95 * len(lengths))], max(lengths)


if __name__ == '__main__':
    for arg in sys.argv[1:]:
        avg, p95, longest = measure(Path(arg))
        print(f'{arg}  mean {avg:.1f}  p95 {p95:.1f}  max {longest:.1f} um')

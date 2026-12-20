"""Count support logic inside the PE band in a placed DEF, using shade.py ownership."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'tools/locality'))
import shade


def measure(path, sizes, box):
    _, cells, nets = shade.M.read_def(path)
    seeds = {n: shade.group_of(n) for n in cells if shade.group_of(n) != 'flow'}
    for net, _, drivers in nets:
        group = shade.group_of(net)
        if group == 'flow':
            continue
        for driver in drivers:
            if not shade.M.REPAIR.match(driver):
                seeds.setdefault(driver, group)
    owners = shade.M.attribute(cells, nets, seeds)
    x0, y0, x1, y1 = box
    inside, total, area, direct = Counter(), Counter(), Counter(), Counter()
    # Fixed physical window around the central blob in CI run 50381567537.
    # Report area as well as height so spreading sideways cannot masquerade
    # as removing support from the grid.
    central = Counter()
    for name, (master, x, y) in cells.items():
        if any(s in master.lower() for s in ('fill', 'decap', 'tap')):
            continue
        if master not in sizes:
            raise ValueError(f'No LEF area for {master}')
        group = owners.get(name, 'unknown')
        if shade.M.REPAIR.match(name):
            group = 'repair'
        if group.startswith(('cell', 'sw')):
            continue
        total[group] += 1
        if x0 <= x < x1 and y0 <= y < y1:
            inside[group] += 1
            area[group] += sizes[master]
            if 490 <= x < 900 and group not in ('unknown', 'repair'):
                central[y] += sizes[master]
            if name in seeds:
                direct[group] += 1
    groups = sorted(total.keys() - {'unknown', 'repair'})
    total_area = sum(central.values())
    def percentile(frac):
        cumulative = 0
        for y in sorted(central):
            cumulative += central[y]
            if cumulative >= total_area * frac:
                return y
        return 0

    return dict(central_um2=round(total_area, 1),
                central_height_80_um=round(percentile(.9) - percentile(.1), 1),
                support_inside=sum(inside[k] for k in groups),
                support_total=sum(total[k] for k in groups),
                support_um2=round(sum(area[k] for k in groups), 1),
                direct_inside=sum(direct[k] for k in groups),
                inside=inside, total=total, box=box)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('deffile', type=Path)
    p.add_argument('lef', nargs='+')
    p.add_argument('--box', nargs=4, type=float, default=[153, 124, 1571, 620],
                   help='lower-left cell origins in [x0,x1) x [y0,y1), in microns')
    args = p.parse_args()
    print(json.dumps(measure(args.deffile, shade.M.read_lef(args.lef), args.box), indent=2))

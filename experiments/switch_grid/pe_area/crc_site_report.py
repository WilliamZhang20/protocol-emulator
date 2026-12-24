"""Compare post-global-route DEFs. Pass site=members.tsv=chip.def per panel."""
import argparse
from pathlib import Path

from crc_sites import SITES
from strip_report import ORDER, area, inside, read_def, read_labels, read_masters, render, stats


def measure(spec, masters):
    name, tsv, path = spec.split('=', 2)
    site = name.split()[-1]
    boxes = SITES[site]
    labels = read_labels(Path(tsv))
    groups = read_def(Path(path), labels, masters)
    pct, _, _, order = stats(groups, boxes[0])
    pe = sum(inside(groups[k], box) for k in ORDER for box in boxes)
    aux = '-'
    if len(boxes) == 2:
        aux = f'{100*inside(groups[124], boxes[1])/area(groups[124]):.1f}'
    print(f'{name}  {pct:.1f}  {aux}  {order}  {pe:.0f}')
    return (name, groups), boxes


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('lef', type=Path)
    parser.add_argument('panels', nargs='+')
    parser.add_argument('--png', type=Path)
    args = parser.parse_args()
    masters = read_masters(args.lef)
    print('site  main_pct  aux_pct  ordered  pe_um2')
    results, guides = zip(*(measure(spec, masters) for spec in args.panels))
    if args.png:
        render(results, args.png, guides)

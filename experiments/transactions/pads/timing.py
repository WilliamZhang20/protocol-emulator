"""Reject incomplete, duplicated or unconstrained GRID15 timing replays."""
import re
import sys
from pathlib import Path


def summarize(log):
    images = log.read_text().split('\nIMAGE ')[1:]
    reports = {}
    pads = {name: [] for name in ('uio_out', 'uio_oe', 'uo_out')}
    for image in images:
        name = image.splitlines()[0]
        if name in reports:
            raise ValueError(f'repeated case {name}')
        checks = re.findall(r'^CHECK (\S+) (min|max)\n(.*?)(?=^CHECK |^PAD |\Z)',image,re.M|re.S)
        if len(checks)!=6:
            raise ValueError(f'{name} missing clock reports')
        values = {}
        for corner, kind, report in checks:
            slack = re.findall(r'^\s*([-0-9.]+)\s+slack \(',report,re.M)
            if len(slack)!=1:
                raise ValueError(f'{name} {corner} {kind} missing path')
            values[corner,kind] = float(slack[0])
        if len(values)!=6:
            raise ValueError('expected three distinct min/max corner pairs')
        for port, margins in pads.items():
            section = image.split('PAD ' + port + '*')
            if len(section) != 2:
                raise ValueError(f'{name} missing or duplicated {port}')
            slack = re.findall(r'^\s*([-0-9.]+)\s+slack \(', section[1].split('PAD ')[0], re.M)
            if len(slack) != 1:
                raise ValueError(f'{name} missing {port} path')
            margins.append(float(slack[0]))
        reports[name]=values
    if len(reports)!=84:
        raise ValueError(f'{len(reports)} of 84 cases')
    print(log.parent.name, {k: min(v) for k, v in pads.items()})
    for delay in ('min','max'):
        worst = [min(v for (_,k),v in row.items() if k==delay) for row in reports.values()]
        print(delay,min(worst),'negative',sum(v<0 for v in worst),list(reports)[worst.index(min(worst))])


if __name__=='__main__':
    for arg in sys.argv[1:]:
        summarize(Path(arg))

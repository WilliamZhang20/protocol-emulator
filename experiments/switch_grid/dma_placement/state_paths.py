"""Measure named stream state and its outgoing routes through buffer/delay cells."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'tools/locality'))
import measure


def family(name):
    if not name.startswith('fabric.'):
        return
    name = name[7:].replace('\\', '')
    if re.match(r'memory\.(addr|stream_banks)\[', name):
        return 'address'
    if re.match(r'(reader|writer)2?\.fifo', name):
        return 'fifo'
    if re.match(r'(reader|writer)2?\.remaining', name):
        return 'remaining'
    if re.match(r'(reader|writer)2?\.', name):
        return 'local-control'
    if re.match(r'(rd|wr)2?_(base|length)', name):
        return 'descriptor'
    if re.match(r'(rd|wr)2?_|written2', name):
        return 'progress'
    if name.startswith('sk_'):
        return 'skid'
    if name.startswith(('pk_', 'accepted')):
        return 'packet'
    if re.match(r'memory\.bank[01]\.(after_grant|issued|rvalid)', name):
        return 'arbiter'


def lengths(path):
    """OpenROAD DEF, one orthogonal segment or via per ROUTED/NEW line."""
    vector = re.compile(r'\( (-?\d+|\*) (-?\d+|\*)(?: -?\d+)? \)')
    wire, interior = Counter(), Counter()
    with path.open() as f:
        for line in f:
            if line.startswith('UNITS DISTANCE'):
                units = float(line.split()[3])
            if line.startswith('NETS '):
                break
        for line in f:
            s = line.strip()
            if s.startswith('END NETS'):
                break
            if s.startswith('- '):
                net = s.split()[1]
            if not s.startswith(('+ ROUTED ', 'NEW ')):
                continue
            pts = vector.findall(s)
            if len(pts) < 2:
                continue
            x, y = (int(v)/units for v in pts[0])
            for a, b in pts[1:]:
                u = x if a == '*' else int(a)/units
                v = y if b == '*' else int(b)/units
                wire[net] += abs(x-u) + abs(y-v)
                if x == u and 153 <= x < 1571:
                    interior[net] += max(0, min(max(y,v),620) - max(min(y,v),124))
                elif y == v and 124 <= y < 620:
                    interior[net] += max(0, min(max(x,u),1571) - max(min(x,u),153))
                x, y = u, v
    return wire, interior


def report(path):
    _, cells, nets = measure.read_def(path)
    drivers = defaultdict(set)
    downstream = defaultdict(list)
    for name, pins, sources in nets:
        for pin in sources:
            drivers[pin].add(name)
        for pin in pins:
            if pin not in sources and pin in cells and cells[pin][0].startswith(
                    ('sg13cmos5l_buf_', 'sg13cmos5l_dlygate')):
                downstream[name].append(pin)
    wire, interior = lengths(path)
    print('group registers bottom in_grid wire_um grid_um')
    groups = defaultdict(Counter)
    seen = set()
    for pin, outputs in drivers.items():
        if pin not in cells:
            continue
        master, x, y = cells[pin]
        if '_df' not in master:
            continue
        keys = {family(o) for o in outputs} - {None}
        if not keys:
            continue
        key, = keys
        c = groups[key]
        c['registers'] += 1
        c['bottom'] += 420 <= x <= 1320 and 4 <= y <= 124
        c['in_grid'] += 153 <= x < 1571 and 124 <= y < 620
        todo = list(outputs)
        while todo:
            name = todo.pop()
            if name in seen:
                continue
            seen.add(name)
            c['wire'] += wire[name]
            c['interior'] += interior[name]
            for stage in downstream[name]:
                todo.extend(drivers[stage])
    for key, c in sorted(groups.items()):
        print(key, c['registers'], c['bottom'], c['in_grid'], round(c['wire']), round(c['interior']))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', type=Path)
    report(parser.parse_args().path)

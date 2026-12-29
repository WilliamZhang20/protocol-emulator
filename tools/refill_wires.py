"""Audit named refill register nets in OpenROAD DEF, including buffer trees."""
import argparse
from collections import defaultdict
from pathlib import Path
import re
from statistics import median


ISLAND = re.compile(r'fabric\.array\.island\[(\d+)\]\.(command|response|row)\[(\d+)\]')


def placement(name):
    link = ISLAND.match(name)
    if link:
        bank, signal, index = link.groups()
        return int(bank), int(index) - (signal == 'command')
    cursor = re.match(r'host\.playback\[(\d+)\]\.(?:cursor\.)?(?:slot|first|limit|stop|repeats)\[', name)
    if cursor:
        return int(cursor[1]), -1


def check_locations(roots, units):
    locations = defaultdict(list)
    for name, x, y in roots:
        key = placement(name)
        if key is not None:
            locations[key].append((x/units, y/units))
    for bank in range(2):
        above = float('inf')
        for row in range(-1, 3):
            points = locations[bank, row]
            label = f'island {bank} ' + ('cursor' if row < 0 else f'row {row}')
            if len(points) < (32 if row < 0 else 18):
                raise ValueError(f'{label} only has {len(points)} named registers')
            x, y = map(median, zip(*points))
            print(f'{label} at ({x:.1f}, {y:.1f}) um, {len(points)} registers')
            expected_y = 600 if row < 0 else 420 - row*167
            if (x >= 862) != bool(bank) or y >= above or abs(y-expected_y) > 83:
                raise ValueError(f'{label} outside its island or out of row order')
            above = y


def group(name):
    if ISLAND.match(name):
        return 'row links'
    if (re.match(r'host\.playback\[\d+\]\.(params|stage\.held)\[', name) or
            re.match(r'fabric\.array\.cell_block\[\d+\]\..*\.(param_data|core\.hdata|core\.hmask)\[', name)):
        return 'parameter data'
    if name.startswith(('host.playback[', 'host.port_step.', 'host.writer.', 'host.reader.',
                        'host.page_', 'host.armed', 'host.filling', 'host.outstanding')):
        return 'playback'
    if '.tile.fence.' in name:
        return 'PE fence'
    if name.startswith('cfg_data_q['):
        return 'config data'
    if name.startswith(('cfg_addr_q[', 'cfg_strobe')):
        return 'configuration'


def report(path, check=False, lengths=None):
    text = path.read_text().replace('\\', '')
    units = int(re.search(r'UNITS DISTANCE MICRONS (\d+)', text)[1])
    cells = {}
    for name, kind, x, y in re.findall(
            r'^\s*- (\S+) (\S+) .*?\+ (?:PLACED|FIXED) \( (\d+) (\d+) \)', text, re.M):
        cells[name] = (kind, int(x), int(y))
    nets = text.split('\nNETS ')[1].split('END NETS')[0]
    loads, buffers, roots = defaultdict(list), {}, []
    inputs, drivers, targets = {}, {}, []
    for block in re.split(r'\n\s*- ', nets)[1:]:
        name = block.split()[0]
        for inst, pin in re.findall(r'\( (\S+) (\w+) \)', block):
            if inst not in cells:
                continue
            kind, x, y = cells[inst]
            if pin == 'D' and '.core.instructions.' in inst:
                targets.append((name, inst))
            if pin in ('X', 'Y', 'Y_N', 'Q_N', 'Q'):
                drivers[name] = (x, y)
            if pin == 'Q' and group(name):
                roots.append((name, x, y))
            elif pin in ('X', 'Y', 'Y_N', 'Q_N', 'Q'):
                if kind.startswith(('sg13cmos5l_buf_', 'sg13cmos5l_dlygate')):
                    buffers[inst] = name
            else:
                loads[name].append(inst)
                if kind.startswith(('sg13cmos5l_buf_', 'sg13cmos5l_dlygate')):
                    inputs[inst] = name
    # Group physical instruction D pins by the first non-buffer driver.
    # The net name can be any one of its many synthesized latch aliases.
    parent = {net: inputs[inst] for inst, net in buffers.items() if inst in inputs}
    stores = defaultdict(set)
    for net, inst in targets:
        while net in parent:
            net = parent[net]
        stores[net].add(inst.split('.')[2])
    if check and (len(targets) != 640 or len(stores) != 64 or
                  any(len(sites) != 1 for sites in stores.values())):
        raise ValueError(f'{len(targets)} instruction bits on {len(stores)} data trees, expected 8 local bytes')
    if stores:
        print(f'instruction data spans up to {max(map(len, stores.values()))} PE(s) per bit')
    roots = [(name, x, y) for name, x, y in roots if name not in stores]
    roots.extend((net, *drivers[net]) for net in stores)
    routed = defaultdict(float)
    if lengths:
        for line in lengths.read_text().replace('\\', '').splitlines():
            fields = line.split()
            if fields and fields[0] == 'grt:':
                net = fields[1]
                while net in parent:
                    net = parent[net]
                routed[net] += float(fields[2])
        if not routed.keys() & stores.keys():
            raise ValueError('no instruction data in the global route report')
    stats = defaultdict(list)
    for name, x, y in roots:
        pending, points = [name], [(x, y)]
        while pending:
            for inst in loads[pending.pop()]:
                if inst in buffers:
                    pending.append(buffers[inst])
                else:
                    points.append(cells[inst][1:])
        hpwl = sum(max(axis)-min(axis) for axis in zip(*points))/units
        kind = 'instruction data' if name in stores else group(name)
        stats[kind].append((hpwl, len(points)-1, len(loads[name]), name))
    if check:
        check_locations(roots, units)
        if any(loads > 11 for _, loads, _, _ in stats['instruction data']):
            raise ValueError('instruction data reaches beyond the ten bytes and local isolation gate')
    for key in ('playback', 'PE fence', 'configuration', 'config data', 'row links', 'parameter data', 'instruction data'):
        if not check and not stats[key]:
            continue
        values = stats[key]
        if not values:
            raise ValueError(f'no {key} roots in {path}')
        spans, sinks, direct, _ = zip(*values)
        print(f'{key}: {len(values)} roots, peak direct loads {max(direct)}, '
              f'peak leaf loads {max(sinks)}, median/max HPWL {median(spans):.1f}/{max(spans):.1f} um')
        print('  longest HPWL', max(values)[3])
        if lengths:
            wires = [(routed[name], name) for *_, name in values]
            print(f'  global route total {sum(w for w, _ in wires):.1f} um, peak {max(wires)[0]:.1f} um')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('layout', type=Path)
    parser.add_argument('--check', action='store_true', help='require both cursors and all six row stages in physical order')
    parser.add_argument('--lengths', type=Path, help='OpenROAD report_wire_length -net * -global_route output')
    args = parser.parse_args()
    report(args.layout, args.check, args.lengths)

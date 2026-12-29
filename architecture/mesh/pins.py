"""Sparse physical input banks shared with the native GRID12 emitter."""
from pathlib import Path


def _read_rows():
    roles = ['EVENT'] * 6 + ['CLEAR', 'DATA', 'SAMPLE'] + ['LOGIC'] * 8
    rows = []
    for line in Path(__file__).with_suffix('.def').read_text().splitlines():
        line = line.partition('//')[0].strip()
        if not line:
            continue
        role, _, values = line.partition('(')
        if len(rows) >= len(roles) or role != roles[len(rows)] or not values.endswith(')'):
            raise ValueError(f'Unexpected GRID12 pin row {line}')
        row = tuple(map(int, values[:-1].split(',')))
        if (row[0] != 0 or len(row) > 12 or len(set(row)) != len(row)
                or any(src not in range(16) for src in row)):
            raise ValueError(f'Invalid GRID12 pin sources {line}')
        rows.append(row)
    if len(rows) != len(roles):
        raise ValueError('Incomplete GRID12 pin table')
    return tuple(rows[:9]), tuple(rows[9:])


TEMPORAL, LOGIC = _read_rows()


def _services():
    rows = {}
    for line in Path(__file__).with_name('services.def').read_text().splitlines():
        if not line or line.startswith('//'):
            continue
        name, values = line[:-1].split('(')
        rows.setdefault(name, []).append(tuple(map(int, values.split(','))))
    if list(rows) != ['WEST_LOGIC','EAST_LOGIC','WEST_TIME','EAST_TIME']:
        raise ValueError('Invalid service bank order')
    for key,(a,b) in rows.items():
        if len(a) != 8 or len(b) != (8 if key.endswith('LOGIC') else 4):
            raise ValueError(f'Invalid service bank width in {key}')
        if len(set(a+b)) != len(a+b) or not set(a+b) <= {*range(32,52),56,57,58}:
            raise ValueError(f'Invalid service sources in {key}')
    return rows


SERVICES = _services()


def service_rows(site, logic):
    return SERVICES[('WEST' if site % 4 < 2 else 'EAST') + ('_LOGIC' if logic else '_TIME')]

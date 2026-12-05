#!/usr/bin/env python3
"""Report unweighted geometric regularity/locality descriptors for 3x6 maps."""
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def population_sd(values):
    mean = sum(values) / len(values)
    return math.sqrt(sum((x - mean) ** 2 for x in values) / len(values))

def summarize(path):
    manifest = json.loads(path.read_text())
    kinds = manifest.get('row_major_kind_map', manifest.get('resource_map'))
    assert len(kinds) == 18
    active = [kind != 'none' for kind in kinds]
    rows = [[kinds[r * 6 + c] for c in range(6)] for r in range(3)]
    cols = [[kinds[r * 6 + c] for r in range(3)] for c in range(6)]
    crc = kinds.index('crc')
    cr, cc = divmod(crc, 6)
    shifters = [i for i, kind in enumerate(kinds) if kind == 'shifter']
    distances = {str(i): abs(i // 6 - cr) + abs(i % 6 - cc) for i in shifters}
    windows = []
    for r in range(2):
        for c in range(5):
            cells = [r*6+c, r*6+c+1, (r+1)*6+c, (r+1)*6+c+1]
            windows.append({'top_left': [r, c], 'cells': cells,
                            'active_count': sum(active[i] for i in cells),
                            'kinds': {k: sum(kinds[i] == k for i in cells)
                                      for k in sorted(set(kinds)) if k != 'none'}})
    return {
        'candidate': manifest.get('candidate', manifest.get('candidate_tree')),
        'row_major_kind_map': kinds,
        'active_cells': sum(active),
        'row_active_counts': [sum(k != 'none' for k in row) for row in rows],
        'column_active_counts': [sum(k != 'none' for k in col) for col in cols],
        'row_active_population_sd': population_sd([sum(k != 'none' for k in row) for row in rows]),
        'column_active_population_sd': population_sd([sum(k != 'none' for k in col) for col in cols]),
        'row_kind_counts': [{k: row.count(k) for k in sorted(set(kinds)) if k != 'none'} for row in rows],
        'overlapping_2x2_region_active_counts': [w['active_count'] for w in windows],
        'overlapping_2x2_region_active_min': min(w['active_count'] for w in windows),
        'overlapping_2x2_region_active_max': max(w['active_count'] for w in windows),
        'crc_cell': crc,
        'shifter_cells': shifters,
        'shifter_manhattan_distance_from_crc': distances,
        'mean_crc_to_shifter_manhattan_distance': sum(distances.values()) / len(distances),
        'max_crc_to_shifter_manhattan_distance': max(distances.values()),
        'regions': windows,
        'manifest_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
    }

results = {v: summarize(ROOT / f'resource_mix_manifest_{v}.json')
           for v in ('16active', '17active')}
out = {'scope': 'static 3x6 resource-map geometry proxies only; not placed-cell or physical locality',
       'grid': {'rows': 3, 'columns': 6, 'overlapping_regions': '2x2 windows'},
       'runner_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
       'candidates': results}
path = ROOT / 'resource_map_geometry_summary.json'
path.write_text(json.dumps(out, indent=2) + '\n')
print(path)

#!/usr/bin/env python3
"""Weight placed PE centroid distances by each named workload's compiler nets."""
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
placed_path = ROOT / 'placed_cell_locality.json'
placed = json.loads(placed_path.read_text())

def describe(variant):
    mapping_path = ROOT / f'named_locality_{variant}.json'
    mapping = json.loads(mapping_path.read_text())
    coords = {x['cell']:x['centroid_um'] for x in
              placed['candidates'][variant]['48-openroad-repairdesignpostgrt']['cells']
              if x['centroid_um'] is not None}
    workloads = {}
    all_edges = []
    for name, result in mapping['results'].items():
        edges = []
        for edge in result.get('communication_edges', []):
            a, b = edge['source_cell'], edge['sink_cell']
            if a not in coords or b not in coords:
                continue
            x1,y1 = coords[a]; x2,y2 = coords[b]
            edge_result = {
                **edge,
                'euclidean_centroid_um':math.dist((x1,y1),(x2,y2)),
                'manhattan_centroid_um':abs(x1-x2)+abs(y1-y2),
            }
            edges.append(edge_result)
        workloads[name] = {
            'edge_count':len(edges),
            'mean_euclidean_centroid_um':sum(e['euclidean_centroid_um'] for e in edges)/len(edges) if edges else None,
            'mean_manhattan_centroid_um':sum(e['manhattan_centroid_um'] for e in edges)/len(edges) if edges else None,
            'shared_region_fraction':sum(e['shared_region'] for e in edges)/len(edges) if edges else None,
            'edges':edges,
        }
        all_edges.extend((name,e) for e in edges)
    distances=[e['euclidean_centroid_um'] for _,e in all_edges]
    manhattan=[e['manhattan_centroid_um'] for _,e in all_edges]
    by_workload=[v['mean_euclidean_centroid_um'] for v in workloads.values()
                 if v['mean_euclidean_centroid_um'] is not None]
    shared=[e['shared_region'] for _,e in all_edges]
    return {
        'compiler_map_sha256':hashlib.sha256(mapping_path.read_bytes()).hexdigest(),
        'placed_centroid_source_sha256':hashlib.sha256(placed_path.read_bytes()).hexdigest(),
        'workload_count':len(workloads),
        'communication_edge_count':len(all_edges),
        'edge_weighted_mean_euclidean_centroid_distance_um':sum(distances)/len(distances) if distances else None,
        'edge_weighted_mean_manhattan_centroid_distance_um':sum(manhattan)/len(manhattan) if manhattan else None,
        'workload_weighted_mean_euclidean_centroid_distance_um':sum(by_workload)/len(by_workload) if by_workload else None,
        'shared_compiler_region_edge_fraction':sum(shared)/len(shared) if shared else None,
        'workloads':workloads,
    }

out={'scope':'Lower-bound PE-centroid distances for named workload net endpoints, weighted by compiler source/sink connections. Not routed wire length, timing, or signoff.',
     'runner_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
     'variants':{v:describe(v) for v in ('16active','17active')}}
out_path=ROOT/'workload_weighted_placed_locality.json'
out_path.write_text(json.dumps(out,indent=2)+'\n')
print(out_path)
for v,d in out['variants'].items():
    print(v,d['communication_edge_count'],d['edge_weighted_mean_euclidean_centroid_distance_um'],
          d['workload_weighted_mean_euclidean_centroid_distance_um'],
          d['shared_compiler_region_edge_fraction'])

#!/usr/bin/env python3
"""Measure source-PE standard-cell centroids from matched OpenROAD DEF stages."""
import hashlib
import json
import math
import re
from pathlib import Path

BASE = Path('/scratch/wzhang20/eda')
ROOT = Path(__file__).resolve().parent
LEF = Path('/scratch/wzhang20/eda/pdk_overlay/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lef/sg13cmos5l_stdcell.lef')
VARIANTS = {
    '16active': ('candidate4_3x6_16active_pnr_retry1', 'resource16_pnr', 3015171),
    '17active': ('candidate4_3x6_17active_pnr_retry1', 'resource17_pnr', 3014922),
}

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def parse_lef(path):
    text=path.read_text(errors='replace')
    result={}
    for m in re.finditer(r'(?m)^MACRO\s+(\S+)(.*?)(?=^END\s+\1\s*$)',text,re.S|re.M):
        size=re.search(r'(?m)^\s*SIZE\s+([0-9.]+)\s+BY\s+([0-9.]+)\s*;',m.group(2))
        if size: result[m.group(1)]=(float(size.group(1)),float(size.group(2)))
    return result

def parse_def(path, areas):
    text=path.read_text(errors='replace')
    section=re.search(r'(?ms)^COMPONENTS\s+\d+\s*;(.*?)^END COMPONENTS',text)
    if not section: raise ValueError(f'no COMPONENTS section: {path}')
    component=re.compile(r'^\s*-\s+(.+?)\s+(\S+)\s+\+\s+PLACED\s+\(\s*(\d+)\s+(\d+)\s*\)\s+(\S+)',re.M)
    group=re.compile(r'fabric\.fabric\.cells\\\[(\d+)\\\]')
    buckets=[[] for _ in range(18)]
    missing_area=[]
    total=0
    for m in component.finditer(section.group(1)):
        name,master,x,y,orient=m.groups()
        cell=group.search(name)
        if not cell: continue
        total+=1
        dims=areas.get(master)
        if dims is None:
            missing_area.append(master)
            continue
        width,height=dims
        if orient in ('E','W','FE','FW'):
            width,height=height,width
        buckets[int(cell.group(1))].append((int(x),int(y),width,height))
    if missing_area: raise ValueError(f'unmatched LEF masters: {sorted(set(missing_area))}')
    result=[]
    for i,items in enumerate(buckets):
        if not items:
            result.append({'cell':i,'instance_count':0,'area_um2':0,'centroid_um':None})
            continue
        area=sum(w*h for _,_,w,h in items)
        cx=sum((x+w*500)*w*h for x,_,w,h in items)/area/1000
        cy=sum((y+h*500)*w*h for _,y,w,h in items)/area/1000
        result.append({'cell':i,'instance_count':len(items),'area_um2':area,
                       'centroid_um':[cx,cy]})
    if sum(x['instance_count'] for x in result)!=total:
        raise ValueError('grouped instance count mismatch')
    return result,total

def measure_stage(variant, info, areas, stage_name):
    tree,run,job=info
    stage=BASE/tree/'src'/'runs'/run/stage_name/'tt_um_protocol_emulator.def'
    cells,total=parse_def(stage,areas)
    coords={x['cell']:x['centroid_um'] for x in cells if x['centroid_um']}
    horizontal=[]; vertical=[]
    for r in range(3):
        for c in range(6):
            a=r*6+c
            if c<5 and a in coords and a+1 in coords:
                horizontal.append({'cells':[a,a+1],'distance_um':math.dist(coords[a],coords[a+1])})
            if r<2 and a in coords and a+6 in coords:
                vertical.append({'cells':[a,a+6],'distance_um':math.dist(coords[a],coords[a+6])})
    d=[x['distance_um'] for x in horizontal+vertical]
    return {'variant':variant,'job_id':job,'stage':stage_name,
            'def_path':str(stage),'def_sha256':sha(stage),'def_bytes':stage.stat().st_size,
            'all_source_grouped_stdcell_instances':total,'cells':cells,
            'logical_horizontal_neighbor_distances':horizontal,
            'logical_vertical_neighbor_distances':vertical,
            'logical_neighbor_distance_summary_um':{
                'count':len(d),'mean':sum(d)/len(d),'min':min(d),'max':max(d),
                'population_sd':math.sqrt(sum((x-sum(d)/len(d))**2 for x in d)/len(d))}}

areas=parse_lef(LEF)
out={'scope':'Source hierarchy grouped by PE index; area-weighted standard-cell centroids from matched detailed-placement DEF. Measures physical placement, not routed communication locality or signoff.',
     'lef_path':str(LEF),'lef_sha256':sha(LEF),
     'runner_sha256':sha(Path(__file__)),
     'candidates':{v:{stage:measure_stage(v,info,areas,stage) for stage in
                       ('41-openroad-detailedplacement','48-openroad-repairdesignpostgrt')}
                   for v,info in VARIANTS.items()}}
path=ROOT/'placed_cell_locality.json'
path.write_text(json.dumps(out,indent=2)+'\n')
print(path)
for v,stages in out['candidates'].items():
    for stage,d in stages.items(): print(v,stage,d['logical_neighbor_distance_summary_um'])

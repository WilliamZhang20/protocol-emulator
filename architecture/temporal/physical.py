"""Derive GRID12 placement constraints from the existing chip manifest."""
import argparse
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
RTL = ('project host_interface config_store config_latch config_block temporal_soc '
       'temporal_memory temporal_pe temporal_array temporal_grid grid_track fabric_tap '
       'switch_track_buf edge_io io_pe tile_logic logic_pe cell_config sink_mux '
       'page_rx stream_reader stream_writer stream_bank sram_wrapper sram_pin_buf sram_pin_ff '
       'sram_pin_dly').split()


def profile(template):
    cfg = json.loads(template.read_text())
    cfg.update(VERILOG_DEFINES=['GRID12','LUT_CASCADE'],
               VERILOG_FILES=[f'dir::{name}.v' for name in RTL],
               MESH_ROWS=3, MESH_COLS=4, MESH_SEED_AREA_SLOTS=False,
               MESH_SEED_PLACEMENT=True, MESH_SEED_SWITCHES=True,
               MESH_SEED_SWITCH_ANCHOR='seq', MESH_REGIONS_GPL_ONLY=True,
               MESH_REGION_GUIDANCE=True, MESH_REGIONS=True)
    # Each tile stays on the same side of the die as its memory engine.
    cfg['MESH_SEED_PE_INSET']=json.dumps(dict(anchors=9, top=205, bottom=0,
        bottom_x=[164,1560],columns=[[3,432],[432,862],[862,1292],[1292,1721]]))
    zones = [
        ('edge',r'^fabric\.(?:pads|edge_units)\.',[160,620,770,707],1),
        ('host',r'^host\.',[770,620,930,707],1),
        ('store',r'^store\.',[930,620,960,707],1),
        ('mem0',r'^fabric\.memory\.island\[0\]\.bank\.',[153,500,420,620],1),
        ('mem1',r'^fabric\.memory\.island\[1\]\.bank\.',[1320,500,1571,620],1),
        ('dma0',r'^fabric\.memory\.island\[0\]\.',[420,500,710,620],1),
        ('dma1',r'^fabric\.memory\.island\[1\]\.',[1030,500,1320,620],1),
        ('descriptors',r'^fabric\.memory\.(reads|writes|endpoint)',[710,500,1030,620],4),
    ]
    cfg['MESH_SEED_ZONES']=json.dumps([dict(name=name,match=rx,box=box,anchor='seq',
                                           seq_stride=stride) for name,rx,box,stride in zones])
    instances=next(iter(cfg['MACROS'].values()))['instances']
    for b in (0,1):
        old=f'fabric.memory.bank{b}.'
        new=f'fabric.memory.island[{b}].bank.'
        for table in (instances,cfg['MANUAL_GLOBAL_PLACEMENTS']):
            keys=[k for k in table if k.startswith(old)]
            if not keys:
                raise ValueError(f'missing bank {b} in base profile')
            for key in keys:
                table[new+key[len(old):]]=table.pop(key)
        cfg['PDN_MACRO_CONNECTIONS']=[entry.replace(old,f'fabric.memory.island.+{b}.+.bank.')
                                      for entry in cfg['PDN_MACRO_CONNECTIONS']]
    return cfg


def audit(cfg, mapped):
    text=mapped.read_text()
    for key in [*next(iter(cfg['MACROS'].values()))['instances'],*cfg['MANUAL_GLOBAL_PLACEMENTS']]:
        if ' \\'+key+' ' not in text:
            raise ValueError(f'missing kept instance {key}')
    for pattern in (r'fabric\.array\.cell_block\[(\d+)\]',r'fabric\.array\.grid\.site\[(\d+)\]'):
        if set(map(int,re.findall(pattern,text))) != set(range(12)):
            raise ValueError(f'incomplete region set {pattern}')
    for zone in json.loads(cfg['MESH_SEED_ZONES']):
        if not re.search(zone['match'][1:],text):
            raise ValueError(f"empty zone {zone['name']}")
    print('Matched all 12 tiles, 12 switches, island zones and',
          len(cfg['MANUAL_GLOBAL_PLACEMENTS']),'SRAM pin cells')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--template',type=Path,default=ROOT/'src/config.json')
    parser.add_argument('--mapped',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    config=profile(args.template)
    if args.mapped:
        audit(config,args.mapped)
    args.output.write_text(json.dumps(config,indent=2)+'\n')

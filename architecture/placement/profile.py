"""Derive GRID12 placement constraints from the existing chip manifest."""
import argparse
import json
from pathlib import Path
import re

from architecture.sources import FILES, ROOT


def profile(template):
    cfg = json.loads(template.read_text())
    # The standalone flow needs the same Tiny Tapeout wrapper fields that
    # the submission tooling normally adds to the checked-in source manifest.
    wrapper = dict(DESIGN_NAME='tt_um_protocol_emulator', VDD_PIN='VPWR', GND_PIN='VGND',
                   DIE_AREA='0 0 1724.16 710.64', RT_MAX_LAYER='Metal4',
                   FP_DEF_TEMPLATE='dir::../tt/tech/ihp-sg13cmos5l/def/tt_block_8x4_pgvdd.def',
                   GPL_BLOCKAGES_AS_CELLS=False, MESH_REGION_MARGIN=4.0,
                   MESH_REGION_CELL_LIMIT=0.85)
    for key,value in wrapper.items():
        cfg.setdefault(key,value)
    cfg['VERILOG_FILES'] = [f'dir::{name}' for name in FILES]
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


def audit_anchors(run):
    """Verify per-site anchors in the actual GPL DEF and their release."""
    # SG13G2 LEF dimensions in DEF units (1000 DBU/um). Both SRAMs are
    # mirrored about X. DEF coordinates are lower-left bounding-box origins.
    macro = 'RM_IHPSG13_1P_1024x8_c2_bm_bist'
    banks = {}
    latch_width, latch_height = 7200, 3780
    bank_width, bank_height = 146880, 336460

    def components(step):
        path, = run.glob(f'*-{step}/*.def')
        pattern = re.compile(
            r'^\s*- (fabric\.array\.(cell_block|grid\.site)\[(\d+)\][^ ]*) '
            r'(\S+) \+ (FIXED|PLACED) \( (\d+) (\d+) \)')
        with path.open() as src:
            for line in src:
                if line.startswith('UNITS DISTANCE MICRONS') and line.split()[3] != '1000':
                    raise ValueError('unexpected DEF scale')
                if macro in line and step == 'openroad-globalplacement':
                    fields = line.split()
                    if fields[:1] == ['-'] and fields[2] == macro:
                        if fields[4] != 'FIXED' or fields[9] != 'FS':
                            raise ValueError(f'unexpected SRAM placement {line}')
                        banks[fields[1]] = tuple(map(int, fields[6:8]))
                match = pattern.match(line.replace('\\',''))
                if match:
                    name, kind, site, master, status, x, y = match.groups()
                    yield name, kind, int(site), master, status, int(x), int(y)

    fixed = {}
    groups = set()
    for name, kind, site, master, status, x, y in components('openroad-globalplacement'):
        if status == 'FIXED':
            if master != 'sg13cmos5l_dlhrq_1':
                raise ValueError(f'unknown anchor dimensions for {master}')
            groups.add((kind,site))
            fixed[name] = (x,y)
    expected = {(kind,i) for kind in ('cell_block','grid.site') for i in range(12)}
    if groups != expected:
        raise ValueError(f'wrong anchor groups {groups ^ expected}')
    if len(banks) != 2:
        raise ValueError(f'expected two fixed SRAMs, found {len(banks)}')
    conflicts = [name for name, (x,y) in fixed.items() for bx,by in banks.values()
                 if x < bx + bank_width and x + latch_width > bx
                 and y < by + bank_height and y + latch_height > by]
    if conflicts:
        raise ValueError(f'{len(conflicts)} anchors intersect SRAM, including {conflicts[0]}')
    print(f'Checked {len(fixed)} anchor footprints against both fixed SRAMs')
    for name, _, _, _, status, x, y in components('project-restoreobstructions'):
        if name in fixed:
            if status != 'PLACED' or fixed[name] != (x,y):
                raise ValueError(f'anchor moved or remained fixed {name}')
            del fixed[name]
    if fixed:
        raise ValueError(f'{len(fixed)} missing anchors after release')
    print('Verified GPL anchors and release for all 12 PEs and 12 switches')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--template',type=Path,default=ROOT/'src/config.json')
    parser.add_argument('--mapped',type=Path)
    parser.add_argument('--run',type=Path,help='LibreLane run directory after anchor release')
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    config=profile(args.template)
    if args.mapped:
        audit(config,args.mapped)
    if args.run:
        audit_anchors(args.run)
    args.output.write_text(json.dumps(config,indent=2)+'\n')

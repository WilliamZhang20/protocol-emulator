"""Derive GRID12 placement constraints from the existing chip manifest."""
import argparse
import json
from pathlib import Path
import re

from architecture.sources import FILES, ROOT
from architecture.placement.connectivity import audit_fanout, audit_hold, audit_reset_chain, audit_ties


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


def audit_reset(path):
    """Check the private synchronizer net after legalization."""
    cells = {}
    linked = False
    with path.open() as src:
        for line in src:
            if 'reset_meta' not in line and 'reset_sync' not in line:
                continue
            fields = line.split()
            if fields[0] == '-' and fields[1] in ('reset_meta', 'reset_sync'):
                cells[fields[1]] = tuple(map(int, fields[6:8]))
            elif '( reset_meta Q )' in line:
                linked = set(re.findall(r'\( (\S+) (\S+) \)', line)) == {
                    ('reset_meta', 'Q'), ('reset_sync', 'D')}
    if not cells:  # Older placement snapshots predate the synchronizer.
        return
    if len(cells) != 2 or not linked:
        raise ValueError('reset_meta must drive reset_sync directly and exclusively')
    distance = sum(abs(a-b) for a,b in zip(cells['reset_meta'], cells['reset_sync'])) / 1000
    print(f'Reset synchronizer separation {distance:.2f} um Manhattan')
    if distance > 50:
        raise ValueError('reset synchronizer spread across placement zones')


def audit_anchors(run):
    """Verify per-site anchors in the actual GPL DEF and their release."""
    # SG13G2 LEF dimensions in DEF units (1000 DBU/um). Both SRAMs are
    # mirrored about X. DEF coordinates are lower-left bounding-box origins.
    macro = 'RM_IHPSG13_1P_1024x8_c2_bm_bist'
    # Read the snapshot's zones so historic runs remain auditable.
    resolved = run / "resolved.json"
    settings = json.loads(resolved.read_text()) if resolved.exists() else {}
    zones = json.loads(settings.get("MESH_SEED_ZONES", "[]"))
    islands = {int(z["name"][-1]): z["box"] for z in zones if z["name"].startswith("integrity")}
    inset = json.loads(settings.get("MESH_SEED_PE_INSET", "{}"))
    columns = inset.get("columns")
    mesh = []
    banks = {}
    latch_width, latch_height = 7200, 3780
    bank_width, bank_height = 146880, 336460

    def components(step):
        path, = run.glob(f'*-{step}/*.def')
        pattern = re.compile(
            r'^\s*- (fabric\.(?:array\.)?(cell_block|grid\.site|integrity)\[(\d+)\][^ ]*) '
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

    # Check anonymous state anchors separately from named latches. The old
    # database has only configuration anchors, so leave its audit intact.
    if inset.get("state_percent"):
        from tools.mesh_placement import datapaths, FLOP
        gpl, = run.glob("*-openroad-globalplacement/*.def")
        release, = run.glob("*-project-restoreobstructions/*.def")
        def locations(path, status):
            result = {}
            with path.open() as src:
                for line in src:
                    if line.startswith("END COMPONENTS"):
                        break
                    if f"+ {status} " in line and (m := FLOP.match(line)):
                        result[m[1]] = (int(m[2]), int(m[3]))
            return result
        if any(z["name"].startswith("link") for z in zones):
            from tools.refill_wires import report
            report(gpl, check=True)
        states = datapaths(gpl, instances=True)
        held = locations(gpl, "FIXED")
        edge = next((z for z in zones if z["name"] == "edge" and z.get("direct_only")), None)
        if edge:
            x0, y0, x1, y1 = edge["box"]
            inside = {name for name, (x, y) in held.items()
                      if x0*1000 <= x < x1*1000 and y0*1000 <= y < y1*1000}
            if inside != set(states["IO"]):
                raise ValueError("I/O guide contains unrelated flops or misses edge state")
            with gpl.open() as stream:
                pads = 0
                for line in stream:
                    if line.startswith("END COMPONENTS"):
                        break
                    if "sg13cmos5l_dlhrq_1 + FIXED" not in line:
                        continue
                    fields = line.split()
                    x, y = map(int, fields[6:8])
                    in_box = x0*1000 <= x < x1*1000 and y0*1000 <= y < y1*1000
                    if in_box != fields[1].startswith("fabric.pads."):
                        raise ValueError(f"wrong I/O guide ownership for {fields[1]}")
                    pads += in_box
                if not pads:
                    raise ValueError("missing pad anchors")
            print(f"Verified {pads} pad latches and {len(inside)} edge registers in the I/O guide")
        freed = locations(release, "PLACED")
        for i in range(12):
            names = set(states[i])
            actual = names.intersection(held)
            if not names or len(actual) != (len(names)*inset["state_percent"]+99)//100:
                raise ValueError(f"wrong state anchor count for PE {i}")
            for name in actual:
                if freed.get(name) != held[name]:
                    raise ValueError(f"state anchor moved or remained fixed {name}")
                x,y = held[name]
                left,right = columns[i%4]
                if x < 1000*left or x+12960 > 1000*right:
                    raise ValueError(f"state anchor outside column {name}")
                mesh.append((name,i,x,y))
        print("Verified state anchors and release for 12 PEs")

    fixed = {}
    groups = set()
    logic_bytes = {}
    guided_bytes = {}
    for name, kind, site, master, status, x, y in components('openroad-globalplacement'):
        if '.paired.tile.config_.byte_q[' in name:
            byte = name.split('.stored.')[0]
            logic_bytes.setdefault(site, set()).add(byte)
            if status == 'FIXED':
                guided_bytes.setdefault(site, set()).add(byte)
        if status == 'FIXED':
            if master != 'sg13cmos5l_dlhrq_1':
                raise ValueError(f'unknown anchor dimensions for {master}')
            if kind == "integrity":
                x0,y0,x1,y1 = islands[site]
                if not (x0*1000 <= x < x1*1000 and y0*1000 <= y < y1*1000):
                    raise ValueError(f"integrity anchor outside its island {name}")
            else:
                mesh.append((name,site,x,y))
            groups.add((kind,site))
            fixed[name] = (x,y)
    expected = {(kind,i) for kind in ('cell_block','grid.site') for i in range(12)}
    expected.update(("integrity", i) for i in islands)
    if groups != expected:
        raise ValueError(f'wrong anchor groups {groups ^ expected}')
    if inset.get("owned_latches"):
        for p in range(12):
            count = sum(name.startswith(f"fabric.array.cell_block[{p}].") for name in fixed)
            if count != inset["anchors"]:
                raise ValueError(f"PE {p} has {count} owned anchors, expected {inset['anchors']}")
        for site, available in logic_bytes.items():
            expected_bytes = min(len(available), inset['anchors'])
            if len(guided_bytes.get(site, ())) != expected_bytes:
                raise ValueError(f"PE {site} needs guides on {expected_bytes} distinct logic bytes")
        print(f"Verified {inset['anchors']} owned latch anchors per PE")
    if len(banks) != 2:
        raise ValueError(f'expected two fixed SRAMs, found {len(banks)}')
    conflicts = [name for name, (x,y) in fixed.items() for bx,by in banks.values()
                 if x < bx + bank_width and x + latch_width > bx
                 and y < by + bank_height and y + latch_height > by]
    if conflicts:
        raise ValueError(f'{len(conflicts)} anchors intersect SRAM, including {conflicts[0]}')
    if columns:
        rows = [[], [], []]
        for name,site,x,y in mesh:
            left,right = columns[site % 4]
            if x < round(left*1000) or x+latch_width > round(right*1000):
                raise ValueError(f'anchor outside column {site%4} at {name}')
            rows[site//4].append(y)
        for upper,lower in zip(rows,rows[1:]):
            if min(upper) < max(lower)+latch_height:
                raise ValueError('mesh anchor rows overlap or run in reverse order')
        print('Verified PE and switch anchor columns and top-to-bottom row order')
    print(f'Checked {len(fixed)} anchor footprints against both fixed SRAMs')
    for name, _, _, _, status, x, y in components('project-restoreobstructions'):
        if name in fixed:
            if status != 'PLACED' or fixed[name] != (x,y):
                raise ValueError(f'anchor moved or remained fixed {name}')
            del fixed[name]
    if fixed:
        raise ValueError(f'{len(fixed)} missing anchors after release')
    print(f'Verified GPL anchors and release for 12 PEs, 12 switches and {len(islands)} integrity units')
    for path in run.glob('*-openroad-detailedplacement/*.def'):
        audit_reset(path)
    for stage, verify in [('prunefanout', audit_fanout), ('compactholdcells', audit_hold),
                          ('localresetties', audit_ties)]:
        for after in run.glob(f'*-project-{stage}/*.def'):
            step = int(after.parent.name.split('-', 1)[0])
            before, = run.glob(f'{step-1:02d}-*/*.def')
            verify(before, after)
    for stage in ('*-openroad-resizertimingpostcts', '*-openroad-resizertimingpostgrt', 'final/def'):
        for path in run.glob(f'{stage}/*.def'):
            audit_reset_chain(path)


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

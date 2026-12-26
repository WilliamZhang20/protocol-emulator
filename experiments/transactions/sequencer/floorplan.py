"""Apply the sequencer placement to an existing GRID15 physical run template."""
import json
from pathlib import Path
import shutil
import argparse
from uniform import ROOT, LAYOUT, replace
from clusters import GROUPS


def configure(config, *, lean=False):
    if lean:
        # Reduce speculative buffering during layout. Keep both SDCs unchanged.
        config.update(PL_RESIZER_HOLD_SLACK_MARGIN=0.08,
                      GRT_RESIZER_HOLD_SLACK_MARGIN=0.15,
                      PL_RESIZER_SETUP_SLACK_MARGIN=0.25,
                      GRT_RESIZER_SETUP_SLACK_MARGIN=1.5,
                      DESIGN_REPAIR_MAX_WIRE_LENGTH=800,
                      GRT_DESIGN_REPAIR_MAX_WIRE_LENGTH=800,
                      PL_RESIZER_SETUP_REPAIR_TNS_PCT=2,
                      GRT_RESIZER_SETUP_REPAIR_TNS_PCT=3)
    if "dir::page_rx.v" not in config["VERILOG_FILES"]:
        config["VERILOG_FILES"].append("dir::page_rx.v")
    # Preserve both macro orientations and every manual pin coordinate.
    for i in range(2):
        old = f'fabric.memory.bank{i}.'
        new = f'fabric.memory.domain[{i}].bank_ram.'
        for items in (config['MANUAL_GLOBAL_PLACEMENTS'],
                      next(iter(config['MACROS'].values()))['instances']):
            for key in list(items):
                if key.startswith(old):
                    items[key.replace(old,new)] = items.pop(key)
        config['PDN_MACRO_CONNECTIONS'] = [
            entry.replace(old,f'fabric.memory.domain.+{i}.+.bank_ram.')
            for entry in config['PDN_MACRO_CONNECTIONS']]
    zones = json.loads(config['MESH_SEED_ZONES'])
    for z in zones:
        name = z['name']
        if name in ('mem0','mem1'):
            z['match'] = rf'^fabric\.memory\.domain\[{name[-1]}\]\.'
        if name in ('crc_strip','aux_crc'):
            z['site'] = 7 if name == 'crc_strip' else 3
            z.pop('box')
    for h,(center,_) in GROUPS.items():
        zones.append(dict(name=f'adapter{h}',site=LAYOUT.index(center),
                          match=rf'^fabric\.fabric\.group_{h}\.',anchor='seq'))
    config['MESH_SEED_ZONES'] = json.dumps(zones)
    return config


def plugin():
    text = (ROOT/'odb_mesh_regions.py').read_text()
    text = replace(text, 'order = [0, 1, 5, 4, 10, 8, 2, 3, 9, 13, 6, 7, 12, 11, 14]',
                   f'order = {list(LAYOUT)}')
    return replace(text, '            bx0, by0, bx1, by1 = zone["box"]', '''            if "site" in zone:
                # The switch is at its owner's lower right corner. Keep
                # the CRC just above it and adapters to its left.
                x, y, w, h = slot[order[zone["site"]]]
                if zone["name"].startswith("adapter"):
                    bx0, bx1 = x + .25*w, x + .62*w
                    by0, by1 = y - .94*h, y - .64*h
                else:
                    bx0, bx1 = x + .63*w, x + .98*w
                    by0, by1 = y - .62*h, y - .08*h
            else:
                bx0, by0, bx1, by1 = zone["box"]''')


def prepare(chip, template, out, *, lean=False):
    if ROOT/'build' not in out.resolve().parents:
        raise ValueError('physical run must be inside build/')
    out.mkdir()
    for name in ('word_plugins','tt'):
        shutil.copytree(template/name,out/name,ignore=shutil.ignore_patterns('__pycache__'))
    for name in ('go','quickroute','grt.tcl'):
        shutil.copy(template/name,out/name)
    shutil.copytree(chip/'src',out/'src',ignore=shutil.ignore_patterns('runs'))
    (out/'word_plugins/odb_mesh_regions.py').write_text(plugin())
    cfg = json.loads((template/'src/run.json').read_text())
    (out/'src/run.json').write_text(json.dumps(configure(cfg, lean=lean),indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('chip', 'template', 'out'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--lean', action='store_true', help='reduce timing repair margins during layout')
    prepare(**vars(parser.parse_args()))

"""Screen one full shifter and three byte shifters with USB encoding in GRID15."""
from pathlib import Path
import argparse
import json
import sys
from feedback import ROOT, WORK, map_chip

# Preserve 6 low coder bits for stuffing, NRZI and direction.
MASKS = {1: 0xfff7, 2: 0x0fff, 5: 0x003f, 6: 0}


def screen(directory):
    images = list(directory.glob('compiled*sw/*.load.json'))
    if not images:
        raise ValueError(f'no GRID15 load images under {directory}')
    for path in images:
        for item in json.loads(path.read_text())['pe_held']:
            if item['kind'] == 'shifter' and item['cell'] != 7:
                if item['value'] & ~MASKS.get(item['reg'], 0xffff):
                    raise ValueError(f'{path.name}: unsupported write {item}')
    print(f'{len(images)} compatible load images (host reconfiguration excluded)', flush=True)


def change(s, old, new):
    assert s.count(old) == 1, old
    return s.replace(old, new)


def generate():
    src = WORK/'mixed'
    src.mkdir(parents=True, exist_ok=True)
    mesh = change((ROOT/'src/mesh.v').read_text(), 'tile_shifter tile(',
                  'tile_shifter #(.BYTE_ONLY(c != 7)) tile(')
    tile = change((ROOT/'src/tile_shifter.v').read_text(), 'module tile_shifter (',
                  'module tile_shifter #(parameter BYTE_ONLY = 0) (')
    tile = change(tile, 'shifter_pe #(.TILE_LINES(1))', 'shifter_pe #(.TILE_LINES(1), .BYTE_ONLY(BYTE_ONLY))')
    sh = change((ROOT/'src/shifter_pe.v').read_text(), 'parameter TILE_LINES = 0',
                'parameter TILE_LINES = 0, parameter BYTE_ONLY = 0')
    for reg, signal, width in [(1, 'cfg_data', 16), (2, 'step_write', 13),
                               (5, 'cfg_data', 16), (6, 'coder2_write', 14)]:
        prefix = f"cfg_addr == 3'd{reg}), .write_bank(cfg_bank), .data("
        sh = change(sh, prefix+signal+')',
                    prefix+f"BYTE_ONLY ? ({signal} & {width}'h{MASKS[reg]:x}) : {signal})")
    for name, rtl in [('mesh', mesh), ('tile_shifter', tile), ('shifter_pe', sh)]:
        (src/(name+'.v')).write_text(rtl)


def prove():
    # Compare each byte tile with the frozen full shifter for every write
    # in its contract. Only the reference's four bank inputs are restricted.
    sys.path.insert(0, str(ROOT/'formal/shifter_pe'))
    from equivalence import prove_sources, REFERENCE
    old = REFERENCE.read_text()
    for reg, expr, width in [(1, 'cfg_data', 16), (2, 'cfg_data[12:0]', 13),
                             (5, 'cfg_data', 16), (6, 'cfg_data[13:0]', 14)]:
        prefix = f"cfg_addr == 3'd{reg}), .write_bank(cfg_bank), .data("
        old = change(old, prefix+expr+')', prefix+f"{expr} & {width}'h{MASKS[reg]:x})")
    new = (WORK/'mixed/shifter_pe.v').read_text()
    new = change(new, 'parameter BYTE_ONLY = 0', 'parameter BYTE_ONLY = 1')
    prove_sources(str(ROOT/'.tools/oss-cad-suite/bin/yosys'), old, new)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('liberty', type=Path)
    parser.add_argument('--images', type=Path, default=ROOT/'build/grid15/current/cascade')
    args = parser.parse_args()
    screen(args.images)
    generate()
    prove()
    print('mixed chip', map_chip('mixed', args.liberty.resolve()))

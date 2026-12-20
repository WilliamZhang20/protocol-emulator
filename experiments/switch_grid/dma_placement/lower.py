"""Reserve a top band during seeding only. Apply top.patch in the experiment copy."""
import json
from pathlib import Path
import sys


def generate(path):
    for name, top, anchor in [('down', 80, 'none'), ('downpk', 80, 'seq'), ('low', 120, 'seq')]:
        cfg = json.loads(path.read_text())
        inset = json.loads(cfg['MESH_SEED_PE_INSET'])
        inset['top'] = top
        for i, point in enumerate(inset['junctions']):
            point[1] -= round(top * (2 if i < 4 else 1) / 3)
        cfg['MESH_SEED_PE_INSET'] = json.dumps(inset)
        zones = json.loads(cfg['MESH_SEED_ZONES'])
        spans = {'packet': (710, 1170), 'first': (1170, 1290), 'second': (1290, 1450)}
        for zone in zones:
            if zone['name'] in spans:
                left, right = spans[zone['name']]
                zone.update(box=[left, 710 - top, right, 704], anchor=anchor)
        cfg['MESH_SEED_ZONES'] = json.dumps(zones)
        (path.parent / f'config_{name}.json').write_text(json.dumps(cfg))


if __name__ == '__main__':
    generate(Path(sys.argv[1]))

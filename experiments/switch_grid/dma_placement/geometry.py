"""Compare the geometry of CI run 48849430585 on both dual-DMA netlists."""
import json
from pathlib import Path
import sys

targets = [[332,470],[731,470],[1162,470],[1410,470],
           [343,219],[680,219],[1050,219],[1392,219]]

if __name__ == '__main__':
    root = Path(sys.argv[1])
    base = json.loads((root/'config_fifo.json').read_text())
    for name in ('native', 'band', 'fixed', 'light', 'ends'):
        cfg = base.copy()
        zones = json.loads(cfg['MESH_SEED_ZONES'])
        inset = {}
        if name == 'native':
            zones = []
        else:
            inset['junctions'] = targets
            if name == 'band':
                inset.update(left0=300, bottom=124)
            if name in ('light', 'ends'):
                zones[0]['anchor'] = 'none'
            if name == 'ends':
                inset.update(anchors=6, cells=[0,4,5,9,10,14])
        cfg.update(MESH_SEED_ZONES=json.dumps(zones), MESH_SEED_PE_INSET=json.dumps(inset))
        with (root/f'config_{name}.json').open('x') as f:
            json.dump(cfg, f)

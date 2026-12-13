"""Relieve the crowded edge box while retaining all three sets of anchors."""
from pathlib import Path
import json
import sys

# x intervals in edge, host, store order. The top strip stays 87 um deep.
original = [(160,440), (440,645), (645,700)]
balanced = [(160,535), (535,670), (670,700)]
swapped = [(325,700), (160,295), (295,325)]
cases = {'guide6': (original,6), 'guide8': (original,8),
         'even6': (balanced,6), 'even10': (balanced,10),
         'swap6': (swapped,6), 'swap10': (swapped,10)}
if __name__=='__main__':
    root = Path(sys.argv[1])
    for tag, (boxes, anchors) in cases.items():
        cfg = json.loads((root/'config_hard3.json').read_text())
        zones = json.loads(cfg['MESH_SEED_ZONES'])
        for zone, (left,right) in zip(zones,boxes):
            zone['box'] = [left,620,right,707]
        inset = json.loads(cfg['MESH_SEED_PE_INSET'])
        inset['anchors'] = anchors
        cfg.update(MESH_SEED_PE_INSET=json.dumps(inset),MESH_SEED_ZONES=json.dumps(zones))
        with (root/f'config_{tag}.json').open('x') as f:
            json.dump(cfg,f)

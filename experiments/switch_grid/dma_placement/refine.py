"""Follow-up using geometry.py's light configuration with the old switch targets."""
import json
from pathlib import Path
import sys

root = Path(sys.argv[1])
base = json.loads((root/'config_light.json').read_text())
for tag, n, bottom, cells in [
    ('six',6,0,range(15)), ('ten',10,0,range(15)),
    ('bend',8,0,[0,3,4,5,8,9,10,14]),
    ('rows',10,60,range(15)), ('endsplus',12,60,[0,3,4,5,8,9,10,14]),
]:
    inset = json.loads(base['MESH_SEED_PE_INSET'])
    inset.update(anchors=n, bottom=bottom, cells=list(cells))
    with (root/f'config_{tag}.json').open('x') as f:
        json.dump(dict(base, MESH_SEED_PE_INSET=json.dumps(inset)), f)

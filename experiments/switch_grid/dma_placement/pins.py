"""Keep pin-side registers at the perimeter in the packed ten-guide layout."""
import json
from pathlib import Path
import sys

root = Path(sys.argv[1])
base = json.loads((root/'config_ten.json').read_text())
for tag, right, bottom in [('corner',450,560),('rim',690,625),('wide',880,646),('long',1110,660)]:
    zones = json.loads(base['MESH_SEED_ZONES'])
    pins = next(z for z in zones if z['name']=='pins')
    pins.update(anchor='seq', box=[160,bottom,right,707])
    with (root/f'config_{tag}.json').open('x') as f:
        json.dump(dict(base, MESH_SEED_ZONES=json.dumps(zones)),f)

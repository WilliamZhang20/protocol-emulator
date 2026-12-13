"""Count tracked, named pin-side register origins inside each run's pins box."""
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'tools/locality'))
import measure


def count(run):
    cfg = json.loads((run/'resolved.json').read_text())
    zones = json.loads(cfg['MESH_SEED_ZONES'])
    zone = next(z for z in zones if z['name'] == 'pins')
    x0, y0, x1, y1 = zone['box']
    deffile, = run.glob('22-*/*.def')
    _, components, nets = measure.read_def(deffile)
    points = {i: components[i][1:] for name, _, drivers in nets
              if re.match(zone['match'], name) for i in drivers
              if i in components and '_df' in components[i][0]}
    inside = sum(x0 <= x <= x1 and y0 <= y <= y1 for x, y in points.values())
    return inside, len(points)


if __name__ == '__main__':
    for path in map(Path, sys.argv[1:]):
        print(path.name, *count(path))

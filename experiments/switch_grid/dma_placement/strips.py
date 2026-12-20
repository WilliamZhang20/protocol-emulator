"""Compare thin service strips with splitting packet and word-network state."""
import json
from pathlib import Path
import sys


def generate(path):
    base = json.loads(path.read_text())
    for name in ('thin', 'bottom', 'splitstate', 'words', 'packet', 'spread'):
        zones = json.loads(base['MESH_SEED_ZONES'])
        service = zones.pop()
        assert service['name'] == 'service'
        if name in ('thin', 'bottom'):
            service.update(box=[210, 14, 1510, 74 if name == 'thin' else 122], anchor='seq')
        else:
            if name != 'packet':
                zones.append(dict(name='words', match=r'^fabric\.(fabric\.word|sk_)',
                                  box=[430, 8, 1290, 94], anchor='seq'))
            if name != 'words':
                zones.append(dict(name='packets', match=r'^fabric\.pk_',
                                  box=[710, 625, 1250, 702], anchor='seq'))
            if name == 'spread':
                zones.append(dict(name='descriptors', match=r'^fabric\.(rd|wr)2?_(base|length)',
                                  box=[1250, 625, 1670, 702], anchor='seq'))
        zones.append(service)
        config = dict(base, MESH_SEED_ZONES=json.dumps(zones))
        (path.parent / f'config_{name}.json').write_text(json.dumps(config))


if __name__ == '__main__':
    generate(Path(sys.argv[1]))
    # Run mirror.py first to include the two alternate SRAM floorplans.
    src = Path(sys.argv[1]).parent
    spread = json.loads((src / 'config_spread.json').read_text())
    for tag in ('flip', 'middle'):
        floorplan = src / f'config_{tag}.json'
        if floorplan.exists():
            trial = json.loads(floorplan.read_text())
            trial['MESH_SEED_ZONES'] = spread['MESH_SEED_ZONES']
            (src / f'config_{tag}spread.json').write_text(json.dumps(trial))

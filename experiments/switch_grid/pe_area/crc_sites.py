"""Create register-only placement variants from a cb-byte LibreLane config."""
import argparse
import json
from pathlib import Path

from channel_strip import BOX, guide

LEFT = [4, 426, 148, 704]
RIGHT = [1576, 426, 1720, 704]
SITES = {
    'seq': [BOX],
    'left': [LEFT],
    'right': [RIGHT],
    'top': [[710, 627, 1560, 707]],
    'center': [BOX, RIGHT],
    'sides': [LEFT, RIGHT],
    'roof': [[710, 627, 1210, 707], [1220, 627, 1560, 707]],
}


def placement(config, name):
    boxes = SITES[name]
    config = guide(config)
    zones = json.loads(config['MESH_SEED_ZONES'])
    zones[-1]['box'] = boxes[0]
    if len(boxes) == 2:
        if 'dir::crc_aux.v' not in config['VERILOG_FILES']:
            config['VERILOG_FILES'].append('dir::crc_aux.v')
        zones.append(dict(name='aux_crc', box=boxes[1], anchor='seq',
                          match=r'^fabric\.fabric\.aux_'))
    config['MESH_SEED_ZONES'] = json.dumps(zones)
    return config


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('config', type=Path)
    parser.add_argument('site', choices=SITES)
    args = parser.parse_args()
    print(json.dumps(placement(json.loads(args.config.read_text()), args.site), indent=2))

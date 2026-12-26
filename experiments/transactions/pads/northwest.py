"""Place GRID15 edge registers immediately east of the northwest CRC strip."""
import json
from pathlib import Path


def configure(path):
    config = json.loads(path.read_text())
    zones = json.loads(config['MESH_SEED_ZONES'])
    edge, = [z for z in zones if z['name'] == 'edge']
    crc, = [z for z in zones if z['name'] == 'crc_strip']
    if crc['box'][2] > 155 or edge['anchor'] != 'seq':
        raise ValueError('expected the upper_deep 8x4 floorplan')
    edge['box'] = [155, 620, 435, 707]
    config['MESH_SEED_ZONES'] = json.dumps(zones)
    path.write_text(json.dumps(config, indent=2) + '\n')


if __name__ == '__main__':
    import sys
    configure(Path(sys.argv[1]))

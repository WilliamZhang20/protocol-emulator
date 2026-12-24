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


# Horizontal extents in micrometres for edge I/O, host and configuration
# store, respectively. Keep the service guide fixed when varying the top.
UPPER = {
    'near': ((160, 770), (770, 930), (930, 960)),
    'bands': ((160, 930), (930, 1090), (1090, 1120)),
    'mid': ((160, 1100), (1100, 1260), (1260, 1290)),
    'span': ((160, 1370), (1370, 1530), (1530, 1560)),
    'flip': ((350, 1560), (160, 320), (320, 350)),
}


TOP_INSETS = {"upper": 150, "upper_deep": 205}


def guide_support(zones, profile):
    if profile == 'original':
        return
    by_name = {zone['name']: zone for zone in zones}
    by_name['service']['anchor'] = 'seq'
    if profile == 'bottom':
        return
    if profile in TOP_INSETS:
        for key in ('mem0', 'mem1', 'dma1', 'dma2', 'service'):
            box = by_name[key]['box']
            box[1], box[3] = 500, 620
        profile = 'near'
    for key, (left, right) in zip(('edge', 'host', 'store'), UPPER[profile]):
        by_name[key]['box'] = [left, 620, right, 707]


def placement(config, name, support='original'):
    boxes = SITES[name]
    config = guide(config)
    zones = json.loads(config['MESH_SEED_ZONES'])
    guide_support(zones, support)
    if support in TOP_INSETS:
        inset = json.loads(config['MESH_SEED_PE_INSET'])
        inset['top'] = TOP_INSETS[support]
        config['MESH_SEED_PE_INSET'] = json.dumps(inset)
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
    parser.add_argument('--support', choices=['original', 'bottom', *UPPER, *TOP_INSETS],
                        default='original', help='temporary support register guides')
    parser.add_argument('--timing-repair', action='store_true',
                        help='use the dual CRC post-CTS and global-route repair margins')
    args = parser.parse_args()
    config = placement(json.loads(args.config.read_text()), args.site, args.support)
    if args.timing_repair:
        config.update(PL_RESIZER_SETUP_SLACK_MARGIN=0.10,
                      GRT_RESIZER_SETUP_SLACK_MARGIN=0.15,
                      PL_RESIZER_HOLD_SLACK_MARGIN=0.25,
                      GRT_RESIZER_HOLD_SLACK_MARGIN=0.25)
    print(json.dumps(config, indent=2))

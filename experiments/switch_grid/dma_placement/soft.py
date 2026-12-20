"""Compare MX floorplans without hard fences or changes to PE and switch guides."""
import json
from pathlib import Path
import sys


def generate(path):
    cfg = json.loads(path.read_text())
    for name in ('soft', 'near', 'heads', 'portside'):
        zones = json.loads(cfg['MESH_SEED_ZONES'])
        service = zones.pop()
        assert service['name'] == 'service'
        if name == 'portside':
            for z in zones:
                if z['name'] in ('mem0', 'mem1'):
                    z['box'][1::2] = [358, 478]
        else:
            # Keep most cells movable. Seed packet readback near the host,
            # descriptors on either side, and the word path toward the DMA.
            for key, match, box in (
                ('packet', r'pk_', [710, 622, 1070, 704]),
                ('first', r'(rd|wr)_(base|length)', [710, 622, 1070, 704]),
                ('second', r'(rd|wr)2_(base|length)', [1070, 622, 1430, 704]),
                ('word', r'fabric\.word|sk_', [710, 8, 1030, 120]),
            ):
                if name == 'near':
                    box = [box[0], 510, box[2], 682] if key != 'word' else [650, 40, 1070, 220]
                if name == 'heads' and key == 'packet':
                    match = r'pk_(head|end|err|count)'
                zones.append(dict(name=key, match=r'^fabric\.(' + match + ')', box=box,
                                  anchor='seq' if name == 'heads' and key == 'packet' else 'none'))
        zones.append(service)
        (path.parent / f'config_{name}.json').write_text(json.dumps(
            dict(cfg, MESH_SEED_ZONES=json.dumps(zones))))


if __name__ == '__main__':
    generate(Path(sys.argv[1]))

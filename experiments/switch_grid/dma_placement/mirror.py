"""Generate MX SRAM trials in a LibreLane sandbox with bottom-left macro origins."""
import json
import math
from pathlib import Path
import sys


def mirror(cfg, y):
    top = round(y + 336.46, 2)
    macro, = cfg['MACROS'].values()
    for inst in macro['instances'].values():
        assert inst['orientation'] == 'R0' and inst['location'][1] == 81
        inst['orientation'] = 'MX'
        inst['location'][1] = y
    for key in ('FP_OBSTRUCTIONS', 'MESH_FP_OBSTRUCTIONS', 'ROUTING_OBSTRUCTIONS'):
        for rect in cfg[key]:
            assert 78 <= rect[-3] < rect[-1] <= 418
            rect[-3], rect[-1] = (round(top + 81 - rect[i], 2) for i in (-1, -3))
    for rect in cfg['GPL_BLOCKAGES']:
        rect[1], rect[3] = round(top + 2.5, 2), round(top + 81, 2)
    # Mirror row order and snap the first legal row above the obstruction.
    pitch = 3.78
    first = math.ceil((top + 2.5) / pitch)
    for name, cell in cfg['MANUAL_GLOBAL_PLACEMENTS'].items():
        assert '.ram.pin.' in name
        row = first + round((75.6 - cell['location'][1]) / pitch)
        cell['location'][1] = round(row * pitch, 2)
        cell['orientation'] = 'N' if row % 2 else 'FS'
    return cfg


if __name__ == '__main__':
    path = Path(sys.argv[1])
    for name, y in [('flip', 81), ('middle', 19.04)]:
        (path.parent / f'config_{name}.json').write_text(json.dumps(mirror(json.loads(path.read_text()), y)))

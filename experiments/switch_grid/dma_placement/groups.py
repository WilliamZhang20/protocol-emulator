"""Vary independent anchor counts for edge I/O, host and configuration."""
import json
from pathlib import Path
import sys

cases = {
    'seed3': (0,0,0), 'edge3': (40,0,0), 'host3': (0,40,0),
    'store3': (0,0,24), 'soft3': (32,20,8), 'mid3': (80,40,16),
    'hard3': (999,999,999), 'decode3': (0,999,999),
}
groups = [
    ('edge',r'^fabric\.fabric\.edge_', [160,620,440,707]),
    ('host',r'^host\.', [440,620,645,707]),
    ('store',r'^store\.', [645,620,700,707]),
]
if __name__ == '__main__':
    root = Path(sys.argv[1])
    cfg = json.loads((root/'config_ten.json').read_text())
    for name, caps in cases.items():
        zones = json.loads(cfg['MESH_SEED_ZONES'])
        assert zones[0]['name']=='pins'
        zones[:1] = [dict(name=k, match=m, box=b, anchor='seq', cap=c)
                     for (k,m,b),c in zip(groups,caps)]
        with (root/f'config_{name}.json').open('x') as f:
            json.dump(dict(cfg,MESH_SEED_ZONES=json.dumps(zones)), f)

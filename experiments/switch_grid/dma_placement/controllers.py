"""Generate the DMA state placement sweep from a merged LibreLane config."""
import json
from pathlib import Path
import sys


def cases(source):
    for name in ('pair', 'pairbanks', 'channels', 'compact', 'central', 'banks', 'ports', 'counters'):
        zones = json.loads(source['MESH_SEED_ZONES'])
        by_name = {z['name']: z for z in zones}
        if name in ('pairbanks', 'banks', 'ports'):
            for bank in ('mem0', 'mem1'):
                by_name[bank]['anchor'] = 'seq'
        for i, suffix in enumerate(('', '2')):
            z = by_name[f'dma{i+1}']
            if name == 'banks':
                continue
            z['match'] = rf'^fabric\.(reader|writer){suffix}\.'
            if name == 'counters':
                z['match'] += '(fifo|remaining|next_addr)'
            if name == 'ports':
                z['match'] = rf'^fabric\.((reader|writer){suffix}\.|(rd|wr){suffix}_(addr|req|byte))'
            if name == 'central':
                z['box'] = [620+240*i, 4, 860+240*i, 124]
            if name in ('channels', 'compact'):
                x = 420+450*i if name == 'channels' else 510+360*i
                w = 220 if name == 'channels' else 130
                z['box'] = [x, 4, x+w, 124]
                z['match'] = rf'^fabric\.reader{suffix}\.'
                zones.insert(zones.index(z)+1, dict(name='write'+suffix, anchor='seq',
                             match=rf'^fabric\.writer{suffix}\.', box=[x+w, 4, x+2*w, 124]))
        yield name, dict(source, MESH_SEED_ZONES=json.dumps(zones))


if __name__ == '__main__':
    path = Path(sys.argv[1])
    for tag, cfg in cases(json.loads(path.read_text())):
        (path.parent / f'config_{tag}.json').write_text(json.dumps(cfg))

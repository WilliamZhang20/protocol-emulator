"""Rebind polled byte receivers to secondary DMA in existing test fixtures."""
import argparse
from pathlib import Path
import json
import shutil
from memory_overlay import ROOT, configure


def migrate(source, dest, pages):
    if ROOT / 'build' not in dest.resolve().parents:
        raise ValueError('use a fresh build/ destination')
    dest.mkdir()
    for path in source.glob('*.mesh.json'):
        meta = json.loads(path.read_text())
        ports = [s['port'] for s in meta['streams'].values()]
        if pages and ports.count('page') == 2:
            for artifact in source.glob(path.name[:-10] + '.*'):
                shutil.copy(artifact, dest)
            continue
        if 'host' not in ports or 'writer2' not in ports:
            continue
        if pages and ports.count('host') > 1:
            continue
        assert meta['dma_buffers']['writer2'] == {'base': 1536, 'bytes': 512}
        for artifact in source.glob(path.name[:-10] + '.*'):
            shutil.copy(artifact, dest)
    configure(dest, pages)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', type=Path)
    p.add_argument('dest', type=Path)
    p.add_argument('--pages', action='store_true')
    args = p.parse_args()
    migrate(args.source, args.dest, args.pages)

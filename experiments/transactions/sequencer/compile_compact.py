"""Compile standalone Spatial programs and legalize the native placements for compact GRID15."""
import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from migrate import fixtures
from locality import optimize


def build(frontend, sources, output):
    if output.exists():
        raise FileExistsError(output)
    if len({p.name for p in sources}) != len(sources):
        raise ValueError('duplicate source basename')
    with TemporaryDirectory(dir=output.parent) as stage:
        root = Path(stage)
        for src in sources:
            if src.suffix != '.spt':
                raise ValueError(f'expected .spt source: {src}')
            path = Path(shutil.copy(src, root))
            subprocess.run([frontend, 'build', path.resolve()], check=True)
            if len(list((root/'target').glob(path.stem + '.*.hex'))) != 1:
                raise ValueError(f'expected one native GRID15 image for {src}')
        fixtures(root/'target', root/'mapped', specialized=True)
        optimize(root/'mapped', root/'compact', compact=True)
        (root/'compact').rename(output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frontend', default='spatial')
    parser.add_argument('output', type=Path)
    parser.add_argument('sources', nargs='+', type=Path)
    args = parser.parse_args()
    build(args.frontend, args.sources, args.output)

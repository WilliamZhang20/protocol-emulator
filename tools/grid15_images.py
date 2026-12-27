"""Rebuild the checked-in dual-CRC pin and timing corpus with the native compiler."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from rx_pages import bind_pages
from grid15_timing import tune_east

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT/'experiments/grid_fabric/reorg/grid15'
CONTRACT = 'mesh_3x5_edgeio_d_grid15_dual'


def sources(compiler):
    sys.path.insert(0, str(compiler/'experiments/arch_study'))
    from grid15_census import workloads
    programs = {Path(n).stem: data for n, data in workloads()}
    study = compiler/'experiments/arch_study/programs'
    programs['dma2_tx'] = (study/'streams_tx2.spt').read_bytes()
    rx = (study/'streams_rx2.spt').read_text()
    programs['dma2_rx'] = programs['streams_rx2'] = rx.encode()
    # Preserve the longer concurrent stream tests and their exact traffic.
    for prefix, first, stride in [('10', 16, 7), ('EF', 239, -9), ('5A', 90, 11)]:
        vector = [(first + stride*i) % 256 for i in range(32)]
        rx, count = re.subn(r'\[0x' + prefix + r',[^\]]+\]', str(vector), rx)
        if count != 2:
            raise ValueError('unexpected streams_rx2 test vectors')
    rx = rx.replace('.read(8)', '.read(32)')
    for period in (12, 14, 16, 20):
        suffix = '' if period == 16 else f'_fast{period}'
        programs['streams_rx2_32'+suffix] = rx.replace('16 cycles', f'{period} cycles').encode()
    return programs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', type=Path, default=ROOT.parent/'protocol-emulator-compiler')
    parser.add_argument('--output', type=Path, default=CORPUS)
    args = parser.parse_args()
    cli = os.environ.get('SPATIAL_FRONTEND', args.compiler/'target/debug/spatial')
    programs = sources(args.compiler.resolve())
    for mode in ('compiled_sw', 'compiled_nibble_sw'):
        dest = args.output/mode
        dest.mkdir(parents=True, exist_ok=True)
        env = dict(os.environ, SPATIAL_FORCE_SPLIT=str(int(mode == 'compiled_nibble_sw')))
        names = sorted({p.name.split('.')[0] for p in (CORPUS/mode).glob('*.hex')})
        if not names:
            raise ValueError(f'no program names in {mode}')
        with tempfile.TemporaryDirectory() as tmp:
            for name in names:
                src = Path(tmp)/(name+'.spt')
                src.write_bytes(programs[name])
                subprocess.run([cli, 'build', src], env=env, check=True, stdout=subprocess.DEVNULL)
                for ext in ('hex', 'plan.json', 'mesh.json', 'load.json'):
                    path = Path(tmp)/'target'/f'{name}.{CONTRACT}.{ext}'
                    text = path.read_text()
                    if ext != 'hex':
                        text = json.dumps(json.loads(text), sort_keys=True, indent=1) + '\n'
                    (dest/path.name).write_text(text)
                bind_pages(dest / f'{name}.{CONTRACT}')
                tune_east(dest / f'{name}.{CONTRACT}')
        print(f'{mode}: {len(names)} dual-CRC images')


if __name__ == '__main__':
    main()

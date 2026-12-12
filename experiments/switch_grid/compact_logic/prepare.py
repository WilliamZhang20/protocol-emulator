"""Repack saved switch-grid images and regenerate their host load sequences."""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from compact import translate

ROOT = Path(__file__).resolve().parents[3]
FORMAT = 'lut36-v1'


def prepare(src, out, compiler):
    files = sorted(src.glob('*.mesh_3x5_edgeio_d_sw.hex'))
    if not files:
        raise ValueError(f'No switch-grid programs in {src}')
    out.mkdir(parents=True, exist_ok=False)
    images = []
    for path in files:
        mesh = json.loads(path.with_suffix('.mesh.json').read_text())
        if mesh.get('logic_format') or mesh['params']['LOGIC'] != "15'd7":
            raise ValueError(f'Unexpected logic encoding in {path}')
        mesh['logic_format'] = FORMAT
        words = path.read_text().split()
        if len(words) != 277:
            raise ValueError(path)
        x = translate(sum(int(w,16) << (32*i) for i,w in enumerate(words)))
        dst = out / path.name
        dst.write_text(''.join(f'{(x>>(32*i))&0xffffffff:08x}\n' for i in range(len(words))))
        dst.with_suffix('.mesh.json').write_text(json.dumps(mesh,indent=1)+'\n')
        shutil.copyfile(path.with_suffix('.plan.json'),dst.with_suffix('.plan.json'))
        images.append(dst)
    subprocess.run([sys.executable,compiler/'backend/hardware/load_sequence.py',*images],check=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('src',type=Path)
    ap.add_argument('out',type=Path)
    ap.add_argument('--compiler',type=Path,default=ROOT.parent/'protocol-emulator-compiler')
    args = ap.parse_args()
    prepare(args.src,args.out,args.compiler)

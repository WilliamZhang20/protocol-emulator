"""Import external Spatial compiler outputs into the GRID12 compiler."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from architecture.compiler.image import CONTRACT
from architecture.compiler.lower import lower_program, write_image
from tools.spatial.spatial_input import NATIVE, decode

def lower(v, interface, profile=None):
    return lower_program(decode(v, interface), interface, profile)


def emit(path, out, profile=None):
    words=path.read_text().split()
    if len(words)!=277:
        raise ValueError('invalid native image size')
    v=sum(int(w,16)<<(32*i) for i,w in enumerate(words))
    data,meta=lower(v,json.loads(path.with_suffix('.mesh.json').read_text()),profile)
    stem=path.name.removesuffix('.'+NATIVE+'.hex')+'.'+CONTRACT
    write_image(out, stem, data, meta, path.with_suffix('.plan.json'))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frontend',default='spatial')
    parser.add_argument('out',type=Path)
    parser.add_argument('inputs',type=Path,nargs='+')
    args=parser.parse_args()
    for path in args.inputs:
        if path.suffix=='.spt':
            with TemporaryDirectory() as wd:
                src=Path(shutil.copy(path,wd))
                subprocess.run([args.frontend,'build',src],check=True)
                options=path.with_suffix('.temporal.json')
                profile=json.loads(options.read_text()) if options.exists() else None
                emit(src.parent/'target'/(src.stem+'.'+NATIVE+'.hex'),args.out,profile)
        else:
            emit(path,args.out)


if __name__=='__main__':
    main()

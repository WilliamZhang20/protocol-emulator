"""Build a versioned, isolated RTL and pin-test candidate from existing images."""
import argparse
import json
from pathlib import Path
import shutil
import tempfile
from study import ROOT, rtl
from fixtures import convert
from verify import audit

BASE = 'mesh_3x5_edgeio_d_grid15_dual'


def package(src, dest, mode, contract):
    paths = list(src.glob('*.hex'))
    if not paths:
        raise ValueError(f'no images in {src}')
    for path in paths:
        if not path.name.endswith('.'+BASE+'.hex'):
            raise ValueError(f'unexpected source contract on {path}')
        vector = [int(w,16) for w in path.read_text().split()]
        if len(vector)!=277 or any(w<0 or w>=1<<32 for w in vector) or vector[-1]>=1<<16:
            raise ValueError(f'bad vector width in {path}')
        for ext in ('.load.json','.mesh.json'):
            meta=json.loads(path.with_suffix(ext).read_text())
            if meta['contract']!=BASE:
                raise ValueError(f'wrong contract in {path.stem+ext}')
        if meta['params']['CFG_BITS']!=8848:
            raise ValueError(f'wrong configuration length in {path}')
    audit(src, (mode,))
    convert(src,dest,mode)
    for path in list(dest.iterdir()):
        if path.name.endswith(('.load.json','.mesh.json')):
            obj=json.loads(path.read_text())
            obj['contract']=contract
            path.write_text(json.dumps(obj,indent=2)+'\n')
        path.rename(path.with_name(path.name.replace('.'+BASE+'.','.'+contract+'.')))


def candidate(mode, output, sources, base):
    if ROOT/'build' not in output.parents or (ROOT not in base.parents and ROOT!=base):
        raise ValueError('use the chip checkout and a new destination inside build/')
    suffix = mode if base==ROOT else mode+'_pages'
    contract = BASE+'_'+suffix
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        dest=Path(tmp)/'candidate'
        dest.mkdir()
        for src in sources:
            package(src,dest/src.name,mode,contract)
        shutil.copytree(base/'src',dest/'src',ignore=shutil.ignore_patterns('runs'))
        (dest/'src/mesh.v').write_text(rtl(mode,base/'src/mesh.v'))
        if mode == 'northwest':
            from northwest import configure
            configure(dest/'src/config.json')
        for name in ('Makefile','.venv','experiments'):
            (dest/name).symlink_to(ROOT/name)
        for name in ('test/Makefile','test/tb.v','test/models','test/peers','test/cocotb_tests','tools/precommit_sim.py'):
            src=base/name
            (dest/name).parent.mkdir(exist_ok=True)
            (shutil.copytree if src.is_dir() else shutil.copy)(src,dest/name)
        for name in ('test/Makefile','test/cocotb_tests/test_chip.py','tools/precommit_sim.py'):
            path=dest/name
            text=path.read_text()
            if BASE not in text:
                raise ValueError(f'missing contract in {name}')
            if name == 'tools/precommit_sim.py':
                text = text.replace("REORG = ROOT / 'experiments/grid_fabric/reorg/grid15'",
                                    "REORG = ROOT")
            path.write_text(text.replace(BASE,contract))
        (dest/'CONTRACT').write_text(contract+'\n')
        dest.rename(output)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=['northwest','local','hybrid','shared','border','pairs'])
    p.add_argument('output',type=Path)
    p.add_argument('sources',nargs='+',type=Path)
    p.add_argument('--pages',action='store_true',help='combine with the memory-study page prototype')
    args=p.parse_args()
    candidate(args.mode,args.output.resolve(),args.sources,
              ROOT/'build/memory-study/page' if args.pages else ROOT)

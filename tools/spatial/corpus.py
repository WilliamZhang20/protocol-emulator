"""Build GRID12 artifacts and record every rejected or accepted native input."""
import argparse
from collections import Counter
import json
from pathlib import Path
from tools.spatial.importer import emit, lower
from tools.spatial.spatial_input import NATIVE


def map_vector(path):
    """Check physical fit only. Bare vectors have no host API or reservations."""
    words=path.read_text().split()
    if len(words)!=277:
        raise ValueError('invalid native image size')
    value=sum(int(w,16) << (32*i) for i,w in enumerate(words))
    lower(value,dict(contract=NATIVE,logic_format='lut30-paired-v2',fabric={}))


def build(root, out, vectors=False):
    out.mkdir(parents=True,exist_ok=False)
    report={}
    pattern='*.hex' if vectors else '*.'+NATIVE+'.hex'
    for path in sorted(root.glob(pattern)):
        name=path.name.split('.')[0]
        try:
            if vectors:
                map_vector(path)
            else:
                emit(path,out)
            report[name]='mapped'
        except ValueError as exc:
            report[name]=str(exc)
    if not report:
        raise ValueError('empty corpus')
    (out/'coverage.json').write_text(json.dumps(report,indent=2)+'\n')
    print(root,Counter(report.values()),flush=True)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--vectors',action='store_true',help='placement only for bare native vectors')
    p.add_argument('--require-all', action='store_true', help='fail on any rejected input')
    args=p.parse_args()
    report = build(args.root, args.out, args.vectors)
    if args.require_all and any(result != 'mapped' for result in report.values()):
        p.error(f'rejected inputs recorded in {args.out / "coverage.json"}')

"""Build GRID12 artifacts and record every rejected or accepted native input."""
import argparse
from collections import Counter
import json
from pathlib import Path
from .lower import NATIVE, emit


def build(root, out):
    out.mkdir(parents=True,exist_ok=False)
    report={}
    for path in sorted(root.glob('*.'+NATIVE+'.hex')):
        name=path.name.split('.')[0]
        try:
            emit(path,out)
            report[name]='mapped'
        except ValueError as exc:
            report[name]=str(exc)
    if not report:
        raise ValueError('empty corpus')
    (out/'coverage.json').write_text(json.dumps(report,indent=2)+'\n')
    print(root,Counter(report.values()),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    args=p.parse_args()
    build(args.root,args.out)

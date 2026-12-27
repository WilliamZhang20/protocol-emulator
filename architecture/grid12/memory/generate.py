"""Lower the same PEak closures used in the Python and SMT checks."""
import argparse
from pathlib import Path
import gc
from peak import family
from architecture.peak_lower import lower
from architecture.grid12.verification.prove import lowered
from architecture.grid12.memory.model import KERNELS

OUT = Path('build/rows')
if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--yosys',default='yosys')
    args = parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    for name, model in KERNELS.items():
        path = OUT/name
        lower(model,name,path)
        # hwtypes registers SMT names until the preceding model is collected.
        gc.collect()
        lowered(family.SMTFamily(),model,name,args.yosys,path.with_suffix('.v'))

"""Report named support DFFs and edge configuration latches in the top strip."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'tools/locality'))
import measure


def counts(run, stage):
    deffile, = run.glob(stage+'-*/*.def')
    _, cells, nets = measure.read_def(deffile)
    sets = {}
    for group, prefix in [('edge','fabric.fabric.edge_'),('host','host.'),('store','store.')]:
        sets[group] = {i for name, _, drivers in nets if name.startswith(prefix)
                       for i in drivers if i in cells and '_df' in cells[i][0]}
    sets['latches'] = {n for n,(cell,_,_) in cells.items()
                       if n.startswith('fabric.fabric.edge_cfg.') and '_dlh' in cell}
    for group, insts in sets.items():
        yield sum(cells[i][2] >= 620 for i in insts), len(insts)


if __name__=='__main__':
    for path in map(Path,sys.argv[2:]):
        print(path.name, *(f'{a}/{b}' for a,b in counts(path,sys.argv[1])))

"""Generate selective guides from sweep.py's config_fifo.json."""
import json
from pathlib import Path
import sys

# Junctions from the pre-DMA2 zpinw global placement log, in microns.
prior = [[463,505],[818,505],[1196,505],[1425,505],
         [353,305],[685,305],[1040,305],[1388,305]]
spread = [[430,505],[780,505],[1130,505],[1480,505],
          [330,270],[695,270],[1060,270],[1425,270]]
top = [0,1,2,3,4]
edges = [0,4,5,9,10,14]
cases = [
    ("oldslot", None, [], 0),
    ("oldsw", prior, [], 0),
    ("oldend", prior, [3,4], 12),
    ("oldtop", prior, top, 6),
    ("oldedge", prior, edges, 6),
    ("spread", spread, [], 0),
    ("spedge", spread, edges, 6),
    ("sptop", spread, top, 6),
]
if __name__ == "__main__":
    root = Path(sys.argv[1])
    base = json.loads((root / 'config_fifo.json').read_text())
    assert base['MESH_SEED_SWITCH_ANCHOR'] == 'seq'
    for tag, targets, cells, count in cases:
        inset = dict(bottom=124, left0=300, anchors=count, cells=cells)
        if targets:
            inset['junctions'] = targets
        with (root / f'config_{tag}.json').open('x') as f:
            json.dump(dict(base, MESH_SEED_PE_INSET=json.dumps(inset)), f, indent=2)
        print(tag)

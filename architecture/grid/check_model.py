"""Sweep the routing table with one source active at a time."""
from pathlib import Path
import sys

from peak import family

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from architecture.grid.datapath import datapath

py = family.PyFamily()
track = datapath(py)()
for code in range(16):
    for source in range(14):
        vector = 1 << source
        result = track(py.BitVector[4](vector & 15), py.BitVector[10](vector >> 4),
                       py.BitVector[4](code))
        assert int(result) == (code == source + 1), (code, source)
print('GRID15 passed all 224 code and source pairs')

"""Lower the GRID15 track selector through Magma and CIRCT."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from architecture.peak_build import generate
from architecture.grid.datapath import datapath

if __name__ == '__main__':
    generate('grid', datapath, 'grid_track', '', output='grid_track.v')

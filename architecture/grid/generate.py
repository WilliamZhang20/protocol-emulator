"""Lower the GRID15 track selector through Magma and CIRCT."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from peak_build import generate

if __name__ == '__main__':
    generate('grid', 'datapath.py', 'step.v', '', output='grid_track.v')

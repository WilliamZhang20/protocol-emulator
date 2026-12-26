"""Repository paths for running the standalone experiment tools."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE.parent/'pads'), str(ROOT/'tools'), str(ROOT)]

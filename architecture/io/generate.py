"""Generate the io PE from the register wrapper and PEak datapath."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from peak_build import generate


if __name__ == '__main__':
    generate('io', 'datapath.py', 'step.v', (HERE / 'control.v.in').read_text())

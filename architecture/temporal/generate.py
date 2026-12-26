"""Generate the shared GRID12 temporal PE and its PEak event controller."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from architecture.peak_build import generate
from architecture.temporal.control import phase_control

if __name__ == '__main__':
    generate('temporal', phase_control, 'phase_control', (HERE/'control.v.in').read_text())

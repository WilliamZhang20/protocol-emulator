"""Generate the logic PE from the register wrapper and PEak datapath."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from architecture.peak_build import generate
from architecture.logic.datapath import datapath


if __name__ == '__main__':
    wrapper = (HERE / 'control.v.in').read_text()
    compatibility = (HERE / 'compatibility.v.in').read_text().rstrip()
    generate('logic', datapath, 'logic_lut', wrapper.replace('@COMPATIBILITY@', compatibility))

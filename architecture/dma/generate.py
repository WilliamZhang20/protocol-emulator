"""Generate both active five-client memory schedulers from one PEak step."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from architecture.peak_build import generate
from architecture.dma.arbiter import arbiter

if __name__ == '__main__':
    generate('dma', arbiter, 'dma_schedule', (HERE / 'control.v.in').read_text(),
             output='stream_bank.v')

"""Generate both active five-client memory schedulers from one PEak step."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from peak_build import generate

if __name__ == '__main__':
    generate('dma', 'arbiter.py', 'schedule.v', (HERE / 'control.v.in').read_text(),
             output='stream_bank.v')

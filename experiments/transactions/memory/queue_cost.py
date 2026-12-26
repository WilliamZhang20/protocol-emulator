"""Area controls for shared DMA. Removing the host port breaks the old ABI."""
import argparse
from pathlib import Path
import shutil
ROOT = Path(__file__).resolve().parents[3]

ONE = """
  assign host_valid = !is_rx && rx_req;
  always @(posedge clk)
    if (!rst_n || !run) begin
      rx_full <= 0;
      rx_over <= 0;
    end else if (host_valid) begin
      if (rx_full && !rx_pop) rx_over <= 1;
      else rx_hold <= rx_byte;
      rx_full <= 1;
    end else if (rx_pop) rx_full <= 0;
"""

NONE = """
  assign host_valid = 0;
  assign rx_full = 0;
  assign rx_over = 0;
  assign rx_hold = 0;
"""


def variant(source, dest, depth):
    if ROOT / 'build' not in dest.resolve().parents:
        raise ValueError('use a new destination in build/')
    dest.mkdir()
    shutil.copytree(source / 'src', dest / 'src')
    (dest / 'Makefile').symlink_to(ROOT / 'Makefile')
    if depth:
        for name in ('.venv', 'experiments'):
            (dest / name).symlink_to(ROOT / name)
        for name in ('test/Makefile', 'test/models', 'test/tb.v', 'test/cocotb_tests',
                     'test/peers', 'tools/precommit_sim.py'):
            item = source / name
            (dest / name).parent.mkdir(exist_ok=True)
            (shutil.copytree if item.is_dir() else shutil.copy)(item, dest / name)
    tile = dest / 'src/tile_shifter.v'
    text = tile.read_text()
    begin = text.index('  // Two-byte host')
    end = text.index('  always @(posedge clk)\n    if (!run || seen_clear)', begin)
    tile.write_text(text[:begin] + (ONE if depth else NONE) + text[end:])


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', type=Path)
    p.add_argument('dest', type=Path)
    p.add_argument('depth', type=int, choices=[0, 1])
    args = p.parse_args()
    variant(args.source, args.dest, args.depth)

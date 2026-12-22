"""Prove the tile's host FIFO against two independent circular pointers."""
from pathlib import Path
import subprocess
import sys
import tempfile

tile = (Path(__file__).resolve().parents[2]/'src/tile_shifter.v').read_text()
queue = tile[tile.index('  reg [7:0] rx_q0'):tile.index('  always @(posedge clk)\n    if (!run || seen_clear)')]
model = """
module queue(input clk, rst_n, run, host_valid, rx_pop, input [7:0] rx_byte,
             output invariant, output match);
  reg rx_over, rx_full;
  reg [7:0] rx_hold;
""" + queue + """
  reg [7:0] a, b;
  reg rd, wr, over;
  reg [1:0] count;
  wire pop = rx_pop && count > 0;
  wire push = host_valid && (count < 2 || pop);
  always @(posedge clk)
    if (!rst_n || !run) begin
      rd <= 0;
      wr <= 0;
      count <= 0;
      over <= 0;
    end else begin
      count <= count + push - pop;
      if (push) begin
        if (wr) b <= rx_byte;
        else a <= rx_byte;
        wr <= !wr;
      end else if (host_valid) over <= 1;
      if (pop) rd <= !rd;
    end
  // Empty slots are uninitialized after reset.
  assign invariant = count <= 2 && count == rx_count && rd == rx_rd_ptr &&
                     wr == rx_wr_ptr && over == rx_over &&
                     (count == 0 || (rd ? b == rx_q1 : a == rx_q0)) &&
                     (count < 2 || (a == rx_q0 && b == rx_q1));
  assign match = rx_full == (count != 0) && over == rx_over &&
                 (!rx_full || rx_hold == (rd ? b : a));
endmodule
"""
with tempfile.TemporaryDirectory() as work:
    (Path(work)/'queue.v').write_text(model)
    subprocess.run([sys.argv[1], '-q', '-p', '''
    read_verilog queue.v;
    prep -top queue;
    sat -verify -seq 2 -set-at 1 rst_n 0 -prove-skip 1 -prove invariant 1;
    sat -verify -seq 2 -set-at 1 invariant 1 -prove-skip 1 -prove invariant 1;
    sat -verify -seq 1 -set invariant 1 -prove match 1;
'''], cwd=work, check=True)

`default_nettype none
// =============================================================================
// config_block: one block of the configuration bus (docs/CONFIG_BUS.md).
//
// A block owns the configuration bytes [BASE, BASE + BYTES) and holds the
// bits MASK marks, one reset latch each (config_latch.v), beside the logic
// they configure; unmarked bits read 0. A byte's latches open while the
// staged write (config_store.v: addr and data registered a clock before
// strobe rises, held until it falls) addresses it, exactly as in
// cell_config.v and the store.
// =============================================================================
module config_block #(
  parameter integer BASE  = 0,
  parameter integer BYTES = 1,
  parameter [8*BYTES-1:0] MASK = {8*BYTES{1'b1}}
) (
  input  wire               strobe,
  input  wire [10:0]        addr,
  input  wire [7:0]         data,
  input  wire               rn,
  output wire [8*BYTES-1:0] q
);
  genvar b, j;
  generate for (b = 0; b < BYTES; b = b + 1) begin: byte_q
    localparam integer ADDR = BASE + b;
    if (MASK[8*b +: 8] != 8'd0) begin: stored
`ifdef GRID12
      localparam CUT = 8;  // Minimum mapped area across all ten address splits.
`else
      localparam CUT = 4;
`endif
      wire page = addr[10:CUT] == ADDR[10:CUT];
      wire en = strobe && page && addr[CUT-1:0] == ADDR[CUT-1:0];
      for (j = 0; j < 8; j = j + 1) begin: bit_
        if (MASK[8*b + j]) begin: latch_
          config_latch latch(.d(data[j]), .en(en), .rn(rn), .q(q[8*b + j]));
        end else begin: zero
          assign q[8*b + j] = 1'b0;
        end
      end
    end else begin: empty
      assign q[8*b +: 8] = 8'd0;
    end
  end endgenerate
endmodule
`default_nettype wire

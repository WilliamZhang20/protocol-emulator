`default_nettype none
`ifndef WINDOW_FABRIC
`define SWITCH_GRID
`endif
// Stage address and data one clock before strobe, then hold through
// closure and settle. The SDC references store.strobe_ff/Q.
// GRID12 invalidates the image on clear. Legacy builds reset the latches.
module config_store (
  input  wire         clk,
  input  wire         rst_n,
  input  wire         clear,
  input  wire         we,
  input  wire [10:0]  addr,
  input  wire [7:0]   data,
  output wire         busy,
  // the staged write, for the tiles' latches
  output wire         strobe,
  output reg  [10:0]  addr_q,
  output reg  [7:0]   data_q,
  output wire         latch_rn,
  // the bits held here
  output wire [527:0] cfg_top         // the switch grid's selectors are held at the switches (mesh.v)
);
  localparam TOP_BYTE = 960;                 // vector bit 7680

  // Is bit i of cfg_top (vector bit 7680 + i) read by the mesh?
  // [288, 528): the edge io units, 80 bits each, of which [76, 80) unused.
`ifdef SWITCH_GRID
  // [128, 288): the window wires, unused with the switch grid;
  // [528, 1168): the switches' selectors, held at each switch (mesh.v, config_block.v)
  // [0, 128) the word network and [288, 528) the edge io units: held beside
  // them (mesh.v word_cfg, edge_cfg; docs/CONFIG_BUS.md step 3). The store
  // is only the write path: it holds no bits.
  function used(input integer i);
    used = 1'b0;
  endfunction
`else
  function used(input integer i);
    used = i >= 288 ? (i - 288) % 80 < 76 :
           i >= 128 || i < 117 || (i >= 117 && i <= 122) || i == 127;
  endfunction
`endif
  function byte_used(input integer b);
    integer j;
    begin
      byte_used = 0;
      for (j = 0; j < 8; j = j + 1)
        if (used(8*b + j)) byte_used = 1;
    end
  endfunction

  reg staged, settle, clear_q;
  always @(posedge clk)
    if (!rst_n) begin
      addr_q  <= 11'd0;
      data_q  <= 8'd0;
      staged  <= 1'b0;
      settle  <= 1'b0;
      clear_q <= 1'b0;
    end else begin
      clear_q <= clear;
      if (we && !busy) begin
        addr_q <= addr;
        data_q <= data;
      end
      staged <= we && !busy;
      settle <= strobe;
    end

  // The strobe flop is a kept IHP cell, store.strobe_ff, so the SDC can name
  // its Q pin as the generated clock's source whatever synthesis calls the
  // net (a synchronous reset, as the other staging flops).
`ifdef SYNTHESIS
  (* keep *) sg13cmos5l_dfrbpq_1 strobe_ff(.CLK(clk), .D(rst_n && staged), .RESET_B(1'b1), .Q(strobe));
`else
  reg strobe_q;
  always @(posedge clk) strobe_q <= rst_n && staged;
  assign strobe = strobe_q;
`endif
  assign busy     = staged || strobe || settle;
  assign latch_rn = rst_n && !clear_q;

  genvar b, j;
  localparam TOP_BYTES = 66;     // with the switch grid, bytes [1026, 1106) are held at the switches
  generate for (b = 0; b < TOP_BYTES; b = b + 1) begin: byte_
    localparam USED = byte_used(b);              // constant: evaluated at elaboration
    localparam [10:0] ADDR = TOP_BYTE + b;
    wire en = USED && strobe && addr_q == ADDR;
    for (j = 0; j < 8; j = j + 1) begin: bit_
      localparam BIT = used(8*b + j);
      if (BIT) begin: stored
        config_latch latch(.d(data_q[j]), .en(en), .rn(latch_rn), .q(cfg_top[8*b + j]));
      end else begin: zero
        assign cfg_top[8*b + j] = 1'b0;
      end
    end
  end endgenerate
endmodule
`default_nettype wire

`default_nettype none
// exp/switch-grid: the switch grid is this branch's fabric; define
// WINDOW_FABRIC for the window fabric (exp/edge-io-c) instead.
`ifndef WINDOW_FABRIC
`define SWITCH_GRID
`endif
// =============================================================================
// config_store: the configuration store's write path.
//
// The host writes the configuration vector (mesh.v describes its layout) a
// byte at a time: byte b holds vector bits [8b, 8b+8). The bits live where
// they are read, one reset latch each, and every unused bit reads 0:
//   - each cell's bits in its tile (cell_config.v), bytes [64c, 64c+64);
//   - the word network (117 bits) and the window wires (160 bits) here,
//     bytes [960, 996), and the edge io units (edge_io.v) at bytes
//     [996, 1026), output as cfg_top (vector bits [7680, 8208)). The
//     address is 11 bits: the third unit's bytes pass 1023.
//
// A write is staged so each latch enable is glitch-free by construction:
//   clock 0  address and data are registered (busy rises)
//   clock 1  strobe rises: the enable of that byte's latches is strobe AND
//            the address decode registered a clock earlier
//   clock 2  strobe falls; the latches close on the still-held data
//   clock 3  busy falls: the next write may change address and data
// The host holds a write while busy. Reset and `clear` (registered first)
// empty the store (latch_rn). The host writes it only while the mesh is
// held, so the PEs load from a complete configuration when the hold is
// released.
//
// The tiles' latches open on the same staged write: strobe, addr_q, data_q
// and latch_rn go to the mesh. mesh_chip.sdc times every latch against the
// generated clock on the `strobe` flop (store.strobe_ff/Q).
// =============================================================================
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
`ifdef SWITCH_GRID
  output wire [1167:0] cfg_top          // + the switches at [528, 1168) (mesh.v)
`else
  output wire [527:0] cfg_top
`endif
);
  localparam TOP_BYTE = 960;                 // vector bit 7680

  // Is bit i of cfg_top (vector bit 7680 + i) read by the mesh?
  // [288, 528): the edge io units, 80 bits each, of which [76, 80) unused.
  function sw_slot(input integer g, input integer s);   // mesh.v slot_exists
    sw_slot = s >= 16 ? 1'b0 : s >= 10 ? 1'b1 : s < 3 ? (g % 4) < 3 :
              s < 6 ? (g % 4) > 0 : s < 8 ? (g / 4) == 1 : (g / 4) == 0;
  endfunction
`ifdef SWITCH_GRID
  // [128, 288): the window wires, unused with the switch grid;
  // [528, 1168): switch g's slot s at 528 + 80g + 5s
  function used(input integer i);
    used = i >= 528 ? sw_slot((i - 528) / 80, ((i - 528) % 80) / 5) :
           i >= 288 ? (i - 288) % 80 < 76 :
           i >= 128 ? 1'b0 : i < 117 || (i >= 117 && i <= 122) || i == 127;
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
`ifdef SWITCH_GRID
  localparam TOP_BYTES = 146;
`else
  localparam TOP_BYTES = 66;
`endif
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

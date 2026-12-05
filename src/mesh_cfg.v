`default_nettype none
// =============================================================================
// mesh_cfg: the configuration store.
//
// The host writes the configuration vector (mesh.v describes its layout) a
// byte at a time: byte b holds vector bits [8b, 8b+8). Only the bits the
// mesh reads are stored (one reset latch each); every other bit reads 0:
//   - sink selectors: 36 bits per cell (6 sinks x 6 bits), 48 for a logic
//     cell (8 sinks);
//   - io and timer cells: their tile field (52 and 64 bits);
//   - the CRC: its shifter link and word-port select (3 bits);
//   - logic cells: the LUT field ([48, 192), [312, 512) of the cell);
//   - the word network (117 bits) and the window wires (160 bits).
//
// A write is staged so each latch enable is glitch-free by construction:
//   clock 0  address and data are registered (busy rises)
//   clock 1  strobe rises: the enable of that byte's latches is strobe AND
//            the address decode registered a clock earlier
//   clock 2  strobe falls; the latches close on the still-held data
//   clock 3  busy falls: the next write may change address and data
// The host holds a write while busy. Reset and `clear` (registered first)
// empty the store. The host writes it only while the mesh is held, so the
// PEs load from a complete configuration when the hold is released.
// =============================================================================
module mesh_cfg (
  input  wire          clk,
  input  wire          rst_n,
  input  wire          clear,
  input  wire          we,
  input  wire [9:0]    addr,
  input  wire [7:0]    data,
  output wire          busy,
  output wire [7967:0] cfg
);
  localparam CFG_BITS = 7968, NBYTES = CFG_BITS / 8;
  localparam CELL_BITS = 512, CELLS_END = 15 * CELL_BITS;

  // Is vector bit i read by the mesh?
  function used(input integer i);
    integer c, o;
    begin
      c = i / CELL_BITS;
      o = i % CELL_BITS;
      if (i >= CELLS_END + 128)    used = 1;                  // window wires
      else if (i >= CELLS_END)     used = i - CELLS_END < 117; // word network
      else if (o >= 192 && o < 312) used = o - 192 < (c == 1 || c == 3 || c == 12 ? 48 : 36);
      else case (c)
        1, 3, 12:             used = (o >= 48 && o < 192) || o >= 312;  // logic: LUT field
        2, 9:                 used = o >= 368 && o < 368 + 52;          // io
        4, 8, 10, 11, 13, 14: used = o >= 368 && o < 368 + 64;          // timer
        6:                    used = o == 368+102 || o == 368+103 || o == 368+106; // crc
        default:              used = 0;                                  // shifters
      endcase
    end
  endfunction
  function byte_used(input integer b);
    integer j;
    begin
      byte_used = 0;
      for (j = 0; j < 8; j = j + 1)
        if (used(8*b + j)) byte_used = 1;
    end
  endfunction

  reg [9:0] addr_q;
  reg [7:0] data_q;
  reg       staged, strobe, settle, clear_q;
  always @(posedge clk)
    if (!rst_n) begin
      addr_q  <= 10'd0;
      data_q  <= 8'd0;
      staged  <= 1'b0;
      strobe  <= 1'b0;
      settle  <= 1'b0;
      clear_q <= 1'b0;
    end else begin
      clear_q <= clear;
      if (we && !busy) begin
        addr_q <= addr;
        data_q <= data;
      end
      staged <= we && !busy;
      strobe <= staged;
      settle <= strobe;
    end
  assign busy = staged || strobe || settle;
  wire latch_rn = rst_n && !clear_q;

  genvar b, j;
  generate for (b = 0; b < NBYTES; b = b + 1) begin: byte_
    wire en = byte_used(b) && strobe && addr_q == b;
    for (j = 0; j < 8; j = j + 1) begin: bit_
      if (used(8*b + j)) begin: stored
        cfg_latch latch(.d(data_q[j]), .en(en), .rn(latch_rn), .q(cfg[8*b + j]));
      end else begin: zero
        assign cfg[8*b + j] = 1'b0;
      end
    end
  end endgenerate
endmodule


// One configuration bit: the IHP reset latch in synthesis, its behaviour in
// simulation (transparent while en, cleared while !rn).
module cfg_latch (
  input  wire d,
  input  wire en,
  input  wire rn,
  output wire q
);
`ifdef SYNTHESIS
  sg13cmos5l_dlhrq_1 u(.D(d), .GATE(en), .RESET_B(rn), .Q(q));
`else
  reg l;
  /* verilator lint_off LATCH */
  always @* if (!rn) l = 1'b0; else if (en) l = d;
  /* verilator lint_on LATCH */
  assign q = l;
`endif
endmodule
`default_nettype wire

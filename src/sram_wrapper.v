/*
 * SPDX-License-Identifier: Apache-2.0
 */

`default_nettype none

// Wraps the foundry 1024-by-8 single-port SRAM macro.
// Presents explicit read, write, and bit-mask controls.
// Keeps BIST pins inactive until a test controller is added.
//
// PIN_REG=1 (the chip's stream banks): every SRAM input comes from a flop
// and every output leaves through a buffer, each a kept IHP cell that
// config.json MANUAL_GLOBAL_PLACEMENTS puts beside its macro pin, so the
// nets on the macro's pins are short by construction. The SRAM's input
// pins accept 0.595 ns of slew (slow corner); A3H signoff (run
// 46299805149) found 1.13 ns on A_ADDR/A_MEN, reached through long
// repeated wires from the bank's request mux, and 0.080 pF on A_DOUT[6]
// (limit 0.064). The flops add one clock of read latency: the bank's
// rvalid follows (stream_bank), and every client already accepts any
// return latency (reader inflight count, host_interface mem_wait).
module sram_wrapper #(parameter PIN_REG = 0) (
    input  wire       clk,
    input  wire       enable,
    input  wire       write_enable,
    input  wire       read_enable,
    input  wire [9:0] address,
    input  wire [7:0] write_data,
    input  wire [7:0] write_mask,
    output wire [7:0] read_data
);
  wire       men, wen, ren;
  wire [9:0] addr;
  wire [7:0] din, dout;
  // The macro's clock: with PIN_REG a kept buffer placed directly above
  // A_CLK (tools/sram_pin_placement.py), so clock tree synthesis ends at a
  // cell beside the pin instead of routing to the pin through the crowded
  // strip beside the macro (bank-streams gds 46546672636: the clock net was
  // routed over the macro, 46 Metal4 shorts).
  wire sram_clk;
  generate if (PIN_REG != 0) begin : pin
    sram_pin_buf ck(.a(clk), .x(sram_clk));
    // {men, wen, ren, address, write_data}: 21 flops.
    wire [20:0] d = {enable, write_enable, read_enable, address, write_data};
    wire [20:0] q;
    genvar k;
    // Each flop reaches its macro pin through a kept delay chain
    // (sram_pin_dly, eight delay gates): the macro's hold requirement at
    // the fast corner is 0.594 ns plus 0.25 ns clock uncertainty, and the
    // clock tree's skew between flop and macro varies by run (+0.161 ns on
    // switch-windows gds 46542967265, whose resizer stopped three delay
    // gates short at -0.162 ns). The chain is fixed margin by construction;
    // the pins have ~17 ns of setup slack to spend.
    wire [20:0] q_ff;
    for (k = 0; k < 21; k = k + 1) begin : in
      sram_pin_ff ff(.clk(clk), .d(d[k]), .q(q_ff[k]));
      sram_pin_dly dly(.a(q_ff[k]), .x(q[k]));
    end
    for (k = 0; k < 8; k = k + 1) begin : out
      sram_pin_buf buf_(.a(dout[k]), .x(read_data[k]));
    end
    assign {men, wen, ren, addr, din} = q;
  end else begin : direct
    assign {men, wen, ren, addr, din} = {enable, write_enable, read_enable, address, write_data};
    assign sram_clk = clk;
    assign read_data = dout;
  end endgenerate

  (* keep *) RM_IHPSG13_1P_1024x8_c2_bm_bist sram (
      .A_CLK(sram_clk),
      .A_MEN(men),
      .A_WEN(wen),
      .A_REN(ren),
      .A_ADDR(addr),
      .A_DIN(din),
      .A_DLY(1'b1),
      .A_DOUT(dout),
      .A_BM(write_mask),
      .A_BIST_CLK(1'b0),
      .A_BIST_EN(1'b0),
      .A_BIST_MEN(1'b0),
      .A_BIST_WEN(1'b0),
      .A_BIST_REN(1'b0),
      .A_BIST_ADDR(10'b0),
      .A_BIST_DIN(8'b0),
      .A_BIST_BM(8'b0)
  );
endmodule
`default_nettype wire

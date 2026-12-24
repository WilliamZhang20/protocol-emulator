`default_nettype none
// =============================================================================
// tile_logic: a logic cell as one self-contained block (HARD_MACROS.md).
//
// Eight sinks feed the logic PE's inputs; its locals are its LUT registers
// or the control actor's outputs (logic_pe.v). The LUT field is
// configuration bits [48, 192) and [312, 512); a host write over the
// parameter port sets the PE's host flags.
// =============================================================================
module tile_logic #(parameter PAIRED_LUTS = 0) (
  input  wire        clk,
  input  wire        rst_n,
  input  wire        run,
  // configuration
  input  wire        cfg_strobe,
  input  wire        cfg_sel,
  input  wire [5:0]  cfg_byte,
  input  wire [7:0]  cfg_data,
  input  wire        cfg_rn,
  // parameter port (param_here: the write addresses this cell)
  input  wire        param_here,
  input  wire [15:0] param_data,
  // fabric
  input  wire [59:0] source,
  input  wire        narrow,
  output wire [3:0]  locals,
  input  wire        seen_clear,
  output reg  [3:0]  seen
);
  wire [511:0] cc;
  cell_config #(.KIND(4)) config_(
    .strobe(cfg_strobe), .sel(cfg_sel), .byte_(cfg_byte), .data(cfg_data),
    .rn(cfg_rn), .cc(cc));

  wire [7:0] s;
  sink_mux #(.SINKS(8)) sinks(.sel(cc[192 +: 48]), .narrow(narrow), .source(source), .sinks(s));

  logic_pe #(.PAIRED_LUTS(PAIRED_LUTS)) core(
    .clk(clk), .rst_n(rst_n), .run(run),
    .cfg({cc[312 +: 56], cc[48 +: 144], cc[368 +: 144]}),
    .in(s), .hw(param_here), .hdata(param_data[3:0]), .hmask(param_data[7:4]),
    .loc(locals));

  always @(posedge clk)
    if (!run || seen_clear) seen <= 4'd0;
    else                    seen <= seen | locals;
endmodule
`default_nettype wire

`default_nettype none
// =============================================================================
// tile_crc: five fabric inputs (init, absorb, emit, data, level) and
// two results (ok, serial out). The host writes the registers directly.
//
// Link: the CRC takes absorb/bit/emit from the shifters beside it
// ({east, west}, wired by the mesh) and gives them its tail bit and check;
// crc_link (configuration bits 368+102..103) says which side is linked.
// =============================================================================
module tile_crc (
  input  wire        clk,
  input  wire        rst_n,
  input  wire        run,
  input  wire        loaded,
  // configuration
  input  wire        cfg_strobe,
  input  wire        cfg_sel,
  input  wire [5:0]  cfg_byte,
  input  wire [7:0]  cfg_data,
  input  wire        cfg_rn,
  // parameter port (param_here: the write addresses this cell)
  input  wire        param_here,
  input  wire [2:0]  param_addr,
  input  wire [15:0] param_data,
  // fabric
  input  wire [59:0] source,
  input  wire        narrow,
  output wire [1:0]  locals,
  // shifter link
  input  wire [1:0]  link_absorb,
  input  wire [1:0]  link_bit,
  input  wire [1:0]  link_emit,
  output wire [1:0]  crc_link,
  output wire        crc_tail,
  output wire        crc_ok
);
  wire [511:0] cc;
  cell_config #(.KIND(3)) config_(
    .strobe(cfg_strobe), .sel(cfg_sel), .byte_(cfg_byte), .data(cfg_data),
    .rn(cfg_rn), .cc(cc));
  wire [143:0] pe_cfg = cc[368 +: 144];
  assign crc_link = pe_cfg[16*6+6 +: 2];

  wire [4:0] s;
  sink_mux #(.SINKS(5)) sinks(.sel(cc[192 +: 48]), .narrow(narrow), .source(source), .sinks(s));

  // Fabric lines: 1 init, 2 absorb, 3 emit; levels 33 data, 34 level.
  wire [63:0] lines = {29'b0, s[4], s[3], 1'b0, 28'b0, s[2], s[1], s[0], 1'b0};

  wire        ok, out, tail;
  wire [31:0] value;
  crc_pe core(
    .clk(clk), .rst_n(rst_n), .enable(run),
    .cfg_we(loaded && param_here), .cfg_addr(param_addr), .cfg_data(param_data),
    .lines(lines), .link_absorb(link_absorb), .link_bit(link_bit), .link_emit(link_emit),
    .out(out), .tail_out(tail), .ok(ok), .value(value));
  assign crc_tail = tail;
  assign crc_ok   = ok;
  assign locals   = {out, ok};
endmodule
`default_nettype wire

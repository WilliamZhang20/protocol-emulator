`default_nettype none
// =============================================================================
// tile_crc: the CRC cell, which is also the word-port PE, as one self-contained
// block (HARD_MACROS.md). Its cell location comes from mesh.v's kind() map.
//
// Sinks: 0 init, 1 absorb, 2 emit, 3 data (level), 4 level, 5 the word
// network's gate. Locals: ok, serial out (or the reader's data available,
// unless configuration bit 368+106 picks out), compare-tap match,
// compare-tap mismatch. The CRC's registers come over the parameter port.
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
  input  wire [51:0] source,
  input  wire        narrow,
  output wire [3:0]  locals,
  input  wire        seen_clear,
  output reg  [3:0]  seen,
  // word port
  input  wire        rd_valid,
  input  wire        tap_match,
  input  wire        tap_mismatch,
  output wire        gate_open,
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

  wire [5:0] s;
  sink_mux #(.SINKS(6)) sinks(.sel(cc[192 +: 48]), .narrow(narrow), .source(source), .sinks(s));
  assign gate_open = s[5];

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
  assign locals   = {tap_mismatch, tap_match, pe_cfg[16*6+10] ? out : rd_valid, ok};

  always @(posedge clk)
    if (!run || seen_clear) seen <= 4'd0;
    else                    seen <= seen | locals;
endmodule
`default_nettype wire

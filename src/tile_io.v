`default_nettype none
// =============================================================================
// tile_io: an io cell as one self-contained block (HARD_MACROS.md).
//
// Holds the cell's configuration, its sink selectors, the io PE, its pad
// drive and its sticky flags. Anything that depends on the cell's number
// is decoded by the mesh and arrives as a select, so both io cells are the
// same block.
//
// Pads: pad A from sinks 0/1 (value, enable), pad B from sinks 2/3. Pad
// field {invert [5], push-pull [4], pad [3:1], used [0]}. A pad is driven
// only while the fabric runs; open drain releases it for a 1.
// =============================================================================
module tile_io (
  input  wire        clk,
  input  wire        run,
  // configuration
  input  wire        cfg_strobe,
  input  wire        cfg_sel,
  input  wire [5:0]  cfg_byte,
  input  wire [7:0]  cfg_data,
  input  wire        cfg_rn,
  // fabric
  input  wire [59:0] source,
  input  wire        narrow,
  output wire [3:0]  locals,
  input  wire        seen_clear,
  output reg  [3:0]  seen,
  // pins
  input  wire [7:0]  pins,
  input  wire [3:0]  host_ev,
  output wire [7:0]  pad_oe,
  output wire [7:0]  pad_out
);
  wire [511:0] cc;
  cell_config #(.KIND(0)) config_(
    .strobe(cfg_strobe), .sel(cfg_sel), .byte_(cfg_byte), .data(cfg_data),
    .rn(cfg_rn), .cc(cc));
  wire [143:0] pe_cfg = cc[368 +: 144];

  wire [5:0] s;
  sink_mux #(.SINKS(6)) sinks(.sel(cc[192 +: 48]), .narrow(narrow), .source(source), .sinks(s));

  io_pe core(.clk(clk), .run(run), .pins(pins), .cfg(pe_cfg[39:0]),
             .host_ev(host_ev), .out(locals));

  wire [5:0] fa = pe_cfg[45:40], fb = pe_cfg[51:46];
  wire va = s[0] ^ fa[5];
  wire vb = s[2] ^ fb[5];
  wire ea = run && fa[0] && s[1] && (fa[4] || !va);
  wire eb = run && fb[0] && s[3] && (fb[4] || !vb);
  assign pad_oe  = (ea ? 8'd1 << fa[3:1] : 8'd0) | (eb ? 8'd1 << fb[3:1] : 8'd0);
  assign pad_out = (ea && fa[4] && va ? 8'd1 << fa[3:1] : 8'd0)
                 | (eb && fb[4] && vb ? 8'd1 << fb[3:1] : 8'd0);

  always @(posedge clk)
    if (!run || seen_clear) seen <= 4'd0;
    else                    seen <= seen | locals;
endmodule
`default_nettype wire

`default_nettype none
// =============================================================================
// edge_io: the chip's I/O functions at the edge of the fabric, beside the
// pins and the host port, instead of in grid cells.
//
// UNITS io units, each the former io cell unchanged: an io PE (four
// conditioned pin events, io_pe.v) and two pad drivers. Their configuration
// is held by config_store (cfg_top); unit u's 80 bits:
//   [39:0]  the io PE's outputs (io_pe.v)
//   [45:40] pad A field, [51:46] pad B field: {invert, push-pull, pad[2:0], used}
//   [75:52] pad sinks 0-3 (pad A value, pad A enable, pad B value, pad B
//           enable), 6 bits each: 0 constant 0, 1 constant 1, v >= 2 grid
//           local v - 2 (cell (v-2)/4, local (v-2)%4)
//   [79:76] unused
// The units' events reach every grid cell: mesh.v appends them to each
// cell's source list. A pad is driven only while the fabric runs; open drain
// releases it for a 1. Pin event and pad timing are the io cell's: two
// synchroniser flops and an event register on the way in, combinational
// from the selected (registered) local on the way out.
// =============================================================================
module edge_io #(
  parameter UNITS = 2
) (
  input  wire                 clk,
  input  wire                 run,
  input  wire [80*UNITS-1:0]  cfg,
`ifdef GRID15
  input  wire [4*UNITS-1:0]   pad_sources,
`else
  input  wire [59:0]          grid_locals,   // local k of cell c at 4c + k
`endif
  output wire [4*UNITS-1:0]   locals,
  input  wire                 seen_clear,
  output reg  [4*UNITS-1:0]   seen,
  input  wire [7:0]           pins,
  input  wire [3:0]           host_ev,
  output reg  [7:0]           pad_oe,
  output reg  [7:0]           pad_out
);
`ifndef GRID15
  wire [63:0] value = {2'd0, grid_locals, 2'b10};
`endif
  wire [7:0]  oe [0:UNITS-1], ov [0:UNITS-1];

  genvar u, k;
  generate for (u = 0; u < UNITS; u = u + 1) begin: unit
    wire [79:0] c = cfg[80*u +: 80];
    io_pe core(.clk(clk), .run(run), .pins(pins), .cfg(c[39:0]),
               .host_ev(host_ev), .out(locals[4*u +: 4]));

`ifdef GRID15
    wire [3:0] s = pad_sources[4*u +: 4];
`else
    wire [3:0] s;
    for (k = 0; k < 4; k = k + 1) begin: sink
      // Select one of four 16-bit banks, then one bit within that bank.
      localparam LO = 4;
      localparam WIDTH = 1 << LO;
      wire [5:0] sel = c[52 + 6*k +: 6];
      reg [WIDTH-1:0] word;
      integer i;
      always @* begin
        word = 0;
        for (i = 0; i < 64/WIDTH; i = i + 1)
          word = word | ({WIDTH{sel[5:LO] == i[5-LO:0]}} & value[i*WIDTH +: WIDTH]);
      end
      assign s[k] = word[sel[LO-1:0]];
    end

`endif
    wire [5:0] fa = c[45:40], fb = c[51:46];
    wire va = s[0] ^ fa[5];
    wire vb = s[2] ^ fb[5];
    wire [7:0] pa = (run && fa[0] && s[1]) ? 8'd1 << fa[3:1] : 8'd0;
    wire [7:0] pb = (run && fb[0] && s[3]) ? 8'd1 << fb[3:1] : 8'd0;
    assign oe[u] = (pa & {8{fa[4] || !va}}) | (pb & {8{fb[4] || !vb}});
    assign ov[u] = (pa & {8{fa[4] && va}}) | (pb & {8{fb[4] && vb}});
  end endgenerate

  integer p;
  always @* begin
    pad_oe  = 8'd0;
    pad_out = 8'd0;
    for (p = 0; p < UNITS; p = p + 1) begin
      pad_oe  = pad_oe  | oe[p];
      pad_out = pad_out | ov[p];
    end
  end

  always @(posedge clk)
    if (!run || seen_clear) seen <= {4*UNITS{1'b0}};
    else                    seen <= seen | locals;
endmodule
`default_nettype wire

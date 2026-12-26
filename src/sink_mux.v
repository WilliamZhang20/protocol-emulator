`default_nettype none
// =============================================================================
// sink_mux: a cell's sink selectors.
//
// Sink k reads selector v from the cell's configuration (6 bits each from
// bit 192, or 5 bits each in a corner cell: `narrow`) and takes
// v = 0 constant 0, v = 1 constant 1, v >= 2 entry v - 2 of the cell's
// source list. The mesh wires each cell's list onto `source`, entries past
// the end tied 0, so every selector value outside the list reads 0.
// =============================================================================
module sink_mux #(
  parameter SINKS = 6,
  parameter USED  = SINKS     // sinks the tile reads: each passes a kept cell
) (
  input  wire [(SINKS > 8 ? 6*SINKS : 48)-1:0] sel,  // six bits per sink, at least 48 bits
  input  wire             narrow,
  input  wire [59:0]      source,
  output wire [SINKS-1:0] sinks
);
  wire [63:0] value = {2'd0, source, 2'b10};

  genvar k;
  generate for (k = 0; k < SINKS; k = k + 1) begin: sink
    wire [5:0] wide  = sel[6*k +: 6];
    wire [5:0] five  = {1'b0, sel[5*k +: 5]};
    wire [5:0] v     = narrow ? five : wide;
    // Decode the bank once for all 8 lanes. Constant inputs drop
    // out at synthesis, including every unavailable route.
    reg [7:0] lane;
    integer bank;
    always @* begin
      lane = 0;
      for (bank = 0; bank < 8; bank = bank + 1)
        lane = lane | ({8{v[5:3] == bank[2:0]}} & value[bank*8 +: 8]);
    end
    wire selected = lane[v[2:0]];
    if (k < USED) begin: used        // a named routing-graph node (fabric_tap.v)
      fabric_tap tap(.a(selected), .x(sinks[k]));
    end else begin: unused
      assign sinks[k] = selected;
    end
  end endgenerate
endmodule
`default_nettype wire

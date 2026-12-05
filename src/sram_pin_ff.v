`default_nettype none
// =============================================================================
// sram_pin_ff: the flop that drives one SRAM input pin.
//
// A kept IHP flop, placed beside its macro pin (config.json
// MANUAL_GLOBAL_PLACEMENTS, from tools/sram_pin_placement.py), so the net
// on the pin is short by construction. Plain logic in simulation.
// =============================================================================
module sram_pin_ff (
  input  wire clk,
  input  wire d,
  output wire q
);
`ifdef SYNTHESIS
  (* keep *) sg13cmos5l_dfrbpq_1 sram_pin_cell(.CLK(clk), .D(d), .RESET_B(1'b1), .Q(q));
`else
  reg r;
  always @(posedge clk) r <= d;
  assign q = r;
`endif
endmodule
`default_nettype wire

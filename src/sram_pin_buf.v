`default_nettype none
// =============================================================================
// sram_pin_buf: a kept IHP buffer at an SRAM pin: on each data output, and
// on the macro's clock (so clock tree synthesis ends at a cell beside A_CLK
// instead of routing to the pin through the strip beside the macro). Placed
// beside its pin like sram_pin_ff. A wire in simulation.
// =============================================================================
module sram_pin_buf (
  input  wire a,
  output wire x
);
`ifdef SYNTHESIS
  (* keep *) sg13cmos5l_buf_4 sram_pin_cell(.A(a), .X(x));
`else
  assign x = a;
`endif
endmodule
`default_nettype wire

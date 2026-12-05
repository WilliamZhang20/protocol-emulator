`default_nettype none
// =============================================================================
// sram_pin_dly: eight kept IHP delay gates between a pin flop and its SRAM
// input, so the input meets the macro's hold requirement (0.594 ns at the
// fast corner, plus clock uncertainty and skew) by construction instead of
// by whatever the resizer inserts. Measured: hold +0.78 ns fast / +2.66 ns
// slow, setup still >= 13.8 ns at the slow corner. A wire in simulation.
// =============================================================================
module sram_pin_dly (
  input  wire a,
  output wire x
);
`ifdef SYNTHESIS
  wire [8:0] t;
  assign t[0] = a;
  genvar i;
  generate for (i = 0; i < 8; i = i + 1) begin: g
    (* keep *) sg13cmos5l_dlygate4sd3_1 d(.A(t[i]), .X(t[i+1]));
  end endgenerate
  assign x = t[8];
`else
  assign x = a;
`endif
endmodule
`default_nettype wire

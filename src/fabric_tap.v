`default_nettype none
// Keep a named timing point on each fabric connection after flattening.
module fabric_tap (
  input  wire a,
  output wire x
);
`ifdef SYNTHESIS
  (* keep *) sg13cmos5l_buf_1 fabric_tap_cell(.A(a), .X(x));
`else
  assign x = a;
`endif
endmodule
`default_nettype wire

`default_nettype none
// Keep a named timing point on each directed GRID12 track.
module switch_track_buf (
  input  wire a,
  output wire x
);
`ifdef SYNTHESIS
  (* keep *) sg13cmos5l_buf_1 switch_track_cell(.A(a), .X(x));
`else
  assign x = a;
`endif
endmodule
`default_nettype wire

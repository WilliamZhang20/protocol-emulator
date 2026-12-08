`default_nettype none
// =============================================================================
// fabric_tap: a kept IHP buffer on one node of the switch-grid routing graph
// (mesh.v SWITCH_GRID: each PE and edge io local the switches read, each
// connection-block output; sink_mux.v: each sink a PE uses). Together with
// the track cells (switch_track_buf.v) every graph node has a named cell
// (…fabric_tap_cell) in the flattened netlist, so static timing can check
// and time every edge of the graph one by one: tools/sta/edges.sh sets one
// edge's selector by set_case_analysis and finds the path through its two
// cells (the edge exists in the layout iff the path does; its delay is the
// path's delay between them). The compiler's graph (protocol-emulator-
// compiler fabric_graph/) is the edge list. A wire in simulation.
// =============================================================================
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

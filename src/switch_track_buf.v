`default_nettype none
// =============================================================================
// switch_track_buf: a kept IHP buffer on one switch-grid track (mesh.v
// SWITCH_GRID, slots 0-9 of a switch: the E, W, N and S tracks). It gives
// every track a named cell (…switch_track_cell) that survives flattening, so
// that
//   - signoff STA can cut the configurable chains at each switch
//     (mesh_chip_sw.sdc: set_disable_timing on the cell), the way FPGA
//     fabrics are signed off per routing segment rather than through every
//     configuration; per-program configured STA (tools/sta/sweep.sh, full
//     mesh_chip.sdc) times the routes a program actually uses;
//   - tools/sta can measure each hop's delay between consecutive cells for
//     the compiler router's delay table.
// A wire in simulation.
// =============================================================================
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

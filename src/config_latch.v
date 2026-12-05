`default_nettype none
// One configuration bit: the IHP reset latch in synthesis, its behaviour in
// simulation (transparent while en, cleared while !rn).
module config_latch (
  input  wire d,
  input  wire en,
  input  wire rn,
  output wire q
);
`ifdef SYNTHESIS
  sg13cmos5l_dlhrq_1 u(.D(d), .GATE(en), .RESET_B(rn), .Q(q));
`else
  reg l;
  /* verilator lint_off LATCH */
  always @* if (!rn) l = 1'b0; else if (en) l = d;
  /* verilator lint_on LATCH */
  assign q = l;
`endif
endmodule
`default_nettype wire

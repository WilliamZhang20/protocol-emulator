`default_nettype none
// Polynomials, seeds and residues are left aligned. Zero low bits keep
// shorter CRCs in the upper part of the register. Serial input is MSB first.
module crc_aux #(parameter W=16) (
  input wire clk, rst_n, run, restart, absorb, emit, data,
  input wire [W-1:0] poly, seed, residue,
  output reg match, output wire serial, raw
);
  reg [W-1:0] state;
  wire [W-1:0] shifted = {state[W-2:0],1'b0};
  wire [W-1:0] step = shifted ^ ({W{data ^ state[W-1]}} & poly);
  wire [W-1:0] upcoming = (!run || restart) ? seed :
                         absorb ? step : emit ? shifted : state;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      state <= 0;
      match <= 0;
    end else begin
      state <= upcoming;
      match <= run && state == residue;
    end
  end
  assign serial = ~state[W-1];
  // Only state-derived outputs may drive the fabric. A predictive tail
  // here would close a combinational cycle through the main CRC.
  assign raw = state[W-1];
endmodule
`default_nettype wire

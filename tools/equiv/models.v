// Behavioural models used identically on both sides of tools/equiv/chip_sec.sh.
module sg13cmos5l_and2_1(input A, B, output X); assign X = A & B; endmodule
module sg13cmos5l_buf_1(input A, output X); assign X = A; endmodule
module sg13cmos5l_buf_4(input A, output X); assign X = A; endmodule
module sg13cmos5l_dlygate4sd3_1(input A, output X); assign X = A; endmodule
module sg13cmos5l_dfrbpq_1(input CLK, input D, input RESET_B, output reg Q);
  always @(posedge CLK or negedge RESET_B) if (!RESET_B) Q <= 1'b0; else Q <= D;
endmodule
module sg13cmos5l_dlhrq_1(input D, input GATE, input RESET_B, output reg Q);
  always @* if (!RESET_B) Q = 1'b0; else if (GATE) Q = D;
endmodule
// SRAM: 64 words; the index folds the upper address bits in, so any
// difference in any address bit still changes which word is touched.
module RM_IHPSG13_1P_1024x8_c2_bm_bist(input A_CLK, input A_MEN, input A_WEN, input A_REN,
  input [9:0] A_ADDR, input [7:0] A_DIN, input A_DLY, output reg [7:0] A_DOUT, input [7:0] A_BM,
  input A_BIST_CLK, input A_BIST_EN, input A_BIST_MEN, input A_BIST_WEN, input A_BIST_REN,
  input [9:0] A_BIST_ADDR, input [7:0] A_BIST_DIN, input [7:0] A_BIST_BM);
  reg [7:0] mem [0:63];
  wire [5:0] i = A_ADDR[5:0] ^ {2'b00, A_ADDR[9:6]};
  always @(posedge A_CLK) if (A_MEN) begin
    if (A_WEN) mem[i] <= (mem[i] & ~A_BM) | (A_DIN & A_BM);
    if (A_REN) A_DOUT <= mem[i];
  end
endmodule

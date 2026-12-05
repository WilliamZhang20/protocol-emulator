module i3c_peer_tb;
  reg clk = 0;
  always #5 clk = ~clk;
endmodule

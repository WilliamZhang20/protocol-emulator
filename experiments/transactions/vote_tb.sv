module vote_tb;
  reg clk=0, reset=1, p=0;
  wire [7:0] sample;
  for (genvar k=0; k<8; k=k+1) begin
    phase_vote dut(.threshold(k[2:0]), .period(4'd5), .sample(sample[k]), .*);
  end
  integer ch;
  initial while (!$feof('h80000000)) begin
    ch = $fgetc('h80000000);
    if (ch >= 0) begin
      reset = ch == 10;
      p = ch == 49;
      #1;
      if (reset) $write("\n");
      else for (integer k=0; k<8; k=k+1)
        if (sample[k]) $write("%c", (p ? 65 : 97) + k);
      clk=1; #1; clk=0; #1;
    end
  end
endmodule

`timescale 1ns/1ps
module arbiter_bound_tb;
  reg clk=0,rst_n=0,enable=0;reg [2:0] req=0;wire [2:0] ready,rvalid;wire [7:0] rdata;
  // Host and writer write; reader requests reads every cycle.
  stream_bank dut(clk,rst_n,enable,req,3'b101,
    {10'd900,10'd100,10'd901},{8'h77,8'h00,8'h55},ready,rvalid,rdata);
  // Exercise every request mask after every possible previous grant on
  // the production host + two reader/writer pairs. Idle cycles keep priority.
  reg [4:0] req5 = 0;
  wire [4:0] ready5;
  stream_bank #(.CLIENTS(5)) bank5(
    .clk(clk), .rst_n(rst_n), .enable(enable), .req(req5), .we(5'b10101),
    .addr(50'd0), .wdata(40'd0), .ready(ready5), .rvalid(), .rdata());
  integer prev_client, mask, offset, idx;
  reg [4:0] expected;
  always #5 clk=~clk;
  integer cycle,denied=0,max_denied=0,grants=0;
  initial begin
    repeat(3) @(negedge clk);rst_n=1;enable=1;req=3'b111;
    for(cycle=0;cycle<30;cycle=cycle+1) begin
      @(posedge clk);
      if(ready!== (cycle%3==0 ? 3'b001 : cycle%3==1 ? 3'b010 : 3'b100))
        $fatal(1,"round robin grant %0d was %b",cycle,ready);
      if(ready[1]) begin grants=grants+1;denied=0;end
      else begin denied=denied+1;if(denied>max_denied) max_denied=denied;end
      @(negedge clk);
    end
    if(max_denied!=2 || grants!=10) $fatal(1,"arbitration bound mismatch");
    $display("PASS: persistent three-client bank arbitration reaches the exact two-cycle reader denial bound");
    req = 0;
    for (prev_client=0; prev_client<5; prev_client=prev_client+1)
      for (mask=0; mask<32; mask=mask+1) begin
        req5 = 5'b1 << prev_client;
        @(negedge clk);
        req5 = 0;
        @(negedge clk);
        req5 = mask[4:0];
        expected = 0;
        for (offset=1; offset<=5; offset=offset+1) begin
          idx = (prev_client + offset) % 5;
          if (req5[idx] && expected == 0) expected[idx] = 1;
        end
        @(posedge clk);
        if (ready5 !== expected)
          $fatal(1,"prev=%0d req=%b got=%b expected=%b",prev_client,req5,ready5,expected);
        @(negedge clk);
      end
    $display("PASS: all 160 five-client arbitration cases including idle and wrap");
    $finish;
  end
endmodule

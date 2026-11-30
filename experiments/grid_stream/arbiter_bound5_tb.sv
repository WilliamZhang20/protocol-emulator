`timescale 1ns/1ps
// mesh_soc STREAMS2: five clients per bank (host, reader, writer, reader 2,
// writer 2). With every client requesting every clock, round-robin grants
// them in turn: each waits exactly four grants, never more.
module arbiter_bound5_tb;
  reg clk=0,rst_n=0,enable=0;reg [4:0] req=0;wire [4:0] ready,rvalid;wire [7:0] rdata;
  grid_stream_bank #(.USE_MACRO(1),.NC(5)) dut(clk,rst_n,enable,req,5'b10101,
    {10'd904,10'd103,10'd902,10'd101,10'd900},{8'h44,8'h00,8'h22,8'h00,8'h11},ready,rvalid,rdata);
  always #5 clk=~clk;
  integer cycle,k;integer denied[0:4];integer max_denied[0:4];integer grants[0:4];
  initial begin
    for(k=0;k<5;k=k+1) begin denied[k]=0;max_denied[k]=0;grants[k]=0;end
    repeat(3) @(negedge clk);rst_n=1;enable=1;req=5'b11111;
    for(cycle=0;cycle<50;cycle=cycle+1) begin
      @(posedge clk);
      if(ready!==5'b00001<<(cycle%5)) $fatal(1,"round robin grant %0d was %b",cycle,ready);
      for(k=0;k<5;k=k+1)
        if(ready[k]) begin grants[k]=grants[k]+1;denied[k]=0;end
        else begin denied[k]=denied[k]+1;if(denied[k]>max_denied[k]) max_denied[k]=denied[k];end
      @(negedge clk);
    end
    for(k=0;k<5;k=k+1) if(max_denied[k]>4 || grants[k]!=10) $fatal(1,"client %0d: max denial %0d, %0d grants",k,max_denied[k],grants[k]);
    // A lone requester is granted at once, whoever had the last grant.
    req=5'b01000;@(posedge clk);if(ready!==5'b01000) $fatal(1,"a lone request waited");
    @(negedge clk);req=0;
    $display("PASS: five-client bank arbitration grants in turn; no client waits more than four grants");
    $finish;
  end
endmodule

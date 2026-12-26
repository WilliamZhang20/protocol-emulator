`include "packed.vh"
module packed_check(input clk, run, rise, sda, accept, request, clear);
  reg valid=0;
  wire [3:0] loc;
  logic_pe #(.PAIRED_LUTS(1)) dut(.clk(clk),.rst_n(valid),.run(run),
    .cfg(`PACKED),.in({2'b0,clear,1'b0,request,accept,sda,rise}),
    .hw(1'b0),.hdata(4'b0),.hmask(4'b0),.loc(loc));
  reg rw, direction, done;
  reg [1:0] left;
  always @(posedge clk) begin
    valid<=1;
    if (valid) assert(loc[2:0]=={done,direction,rw});
    if (!valid || !run) begin
      rw<=0; direction<=0; done<=0; left<=0;
    end else begin
      if (rise) rw<=sda;
      if (clear) direction<=0;
      else if (accept) direction<=rw;
      done<=left==1 && !request;
      if (left<=1 && request) left<=3;
      else if (left!=0) left<=left-1;
    end
  end
endmodule

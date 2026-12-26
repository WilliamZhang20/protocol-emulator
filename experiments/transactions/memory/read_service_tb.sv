`timescale 1ns/1ps
// Real reader 2 and registered SRAM banks. A deadline starts after the
// first byte is available. Missing the next deadline counts as starvation.
module read_service_tb;
  reg clk=0, rst_n=0, enable=0, start=0, filling=1, host_bank=0;
  reg [10:0] base, pointer;
  reg [4:0] pressure=0;
  wire request, valid, done;
  wire [10:0] address;
  wire [7:0] byte_out;
  wire [4:0] ready, rvalid;
  wire [39:0] rdata;
  reg consume=0;
  integer period, gap, crossing, busy, first, latest, prior, misses, pos, cycle;
  function [7:0] pattern(input [10:0] a);
    pattern=a[7:0] ^ (a[10] ? 8'had : 8'h32);
  endfunction
  task tick;
    #5; clk=1; #5; clk=0;
  endtask
  stream_memory #(.CLIENTS(5)) memory(.clk(clk),.rst_n(rst_n),.enable(enable),
    .cfg_we(!enable),.cfg_routes({3{host_bank}}),
    .stream_banks({1'b1,address[10],2'b11}),
    .req(pressure | {1'b0,request,2'b0,filling}),.we({4'b0,filling}),
    .addr({10'd0,address[9:0],20'd0,pointer[9:0]}),
    .wdata({32'd0,pattern(pointer)}),.ready(ready),.rvalid(rvalid),.rdata(rdata));
  stream_reader reader(.clk(clk),.rst_n(rst_n),.enable(1'b1),.start(start),
    .base(base),.length(11'd256),.req(request),.ready(ready[3]),.addr(address),
    .rvalid(rvalid[3]),.rdata(rdata[31:24]),.valid(valid),.consume(consume),
    .data(byte_out),.done(done));
  initial begin
    if (!$value$plusargs("period=%d",period)) period=5;
    if (!$value$plusargs("gap=%d",gap)) gap=0;
    if (!$value$plusargs("crossing=%d",crossing)) crossing=0;
    if (!$value$plusargs("busy=%d",busy)) busy=0;
    base=crossing ? 896 : 1024;
    tick(); rst_n=1;
    for (integer i=0;i<256;i++) begin
      pointer=base+i;
      if (i==0 || host_bank!=pointer[10]) begin
        host_bank=pointer[10]; enable=0; tick(); enable=1;
      end
      #1; if (!ready[0]) $fatal(1,"initial write blocked");
      tick();
    end
    filling=0; tick(); tick();
    pressure=busy ? 5'b10111 : 0;
    start=1; tick(); start=0;
    first=-1; latest=0; prior=-1; misses=0; pos=0;
    for(cycle=0;cycle<20000 && !done;cycle++) begin
      enable=gap ? cycle%gap!=0 : 1;
      #1;
      if(first<0 && valid) first=cycle;
      consume=0;
      if(first>=0 && (cycle-first)%period==0) begin
        if(!valid) misses++;
        else begin
          if(byte_out !== pattern(base+pos)) $fatal(1,"bad return at %0d",pos);
          consume=1;
          if(prior>=0 && cycle-prior>latest) latest=cycle-prior;
          prior=cycle;
          pos++;
        end
      end
      tick();
    end
    if(pos!=256 || !done) $fatal(1,"reader failed to drain");
    $display("busy=%0d crossing=%0d gap=%0d period=%0d first=%0d max_spacing=%0d misses=%0d",
      busy,crossing,gap,period,first,latest,misses);
  end
endmodule

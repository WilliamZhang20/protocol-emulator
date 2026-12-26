`timescale 1ns/1ps
// Same bench for source and mapped netlists. Inspect PE ports only.
module trace_tb;
  reg clk=0, rst_n, run, cfg_strobe, param_we, clear, din, sample, tx_valid, rx_ready;
  reg [5:0] cfg_addr, events;
  reg [7:0] cfg_data;
  reg [15:0] param_data, tx_data;
  wire cfg_rn=rst_n;
  wire tx_ready,serial,rx_valid,fault,level,active,near_limit;
  wire [15:0] rx_data;
  wire [3:0] pulse,pc_out;
  phase_pe
`ifndef MAPPED
    #(.ROLE(`ROLE),.DEPTH(`DEPTH),.SPLIT(`SPLIT))
`endif
    dut(.*);
  reg [63:0] vector;
  integer f,rc;
  reg [2047:0] path;
  initial begin
    if (!$value$plusargs("in=%s",path)) $fatal(1,"missing input");
    f=$fopen(path,"r");
    if (!f) $fatal(1,"open");
    while (!$feof(f)) begin
      rc=$fscanf(f,"%h\n",vector);
      if (rc!=1) $fatal(1,"bad stimulus");
      {rst_n,run,cfg_strobe,cfg_addr,cfg_data,param_we,param_data,events,
       clear,din,sample,tx_valid,tx_data,rx_ready}=vector[60:0];
      #10;
      if (run) $write("%b ",tx_ready);
      clk=1; #10;
      if (run) $display("%h %h %b %b %b %b %h %b %b",pc_out,pulse,active,
                       level,near_limit,serial,rx_data,rx_valid,fault);
      clk=0; #10;
    end
  end
endmodule

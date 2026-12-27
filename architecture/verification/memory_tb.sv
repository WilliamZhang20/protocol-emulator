`timescale 1ns/1ps
module memory_tb;
  bit clk,rst_n,host_req,host_we;
  bit [10:0] host_addr;
  bit [7:0] host_wdata;
  wire host_ready,host_rvalid;
  wire [7:0] host_rdata;
  bit [1:0] rd_start,wr_start,rd_ready,wr_valid;
  bit [21:0] rd_base,wr_base,rd_length,wr_length;
  bit [15:0] wr_data;
  wire [1:0] rd_active,wr_active,rd_done,wr_done,rd_error,wr_error,rd_valid,rd_last,wr_ready;
  wire [15:0] rd_data;
  wire [21:0] wr_count;
  wire page_valid=1'b0;
  wire page_ready;
  wire [8:0] page_offset=0;
  wire [7:0] page_data=0;
  temporal_memory dut(.*);
  always #5 clk=~clk;
  reg [7:0] refmem [0:2047];
  integer i,k,cycles,reads[0:1],writes[0:1],a;
  reg [1:0] held;
  reg [15:0] prior;
  reg [1:0] hvalid;
  reg [7:0] h0,h1;
  task automatic step;
    begin
      #1;
      if(host_rvalid!==hvalid[1] || (host_rvalid && host_rdata!==h1)) $fatal(1,"host mismatch");
      hvalid={hvalid[0],host_ready && !host_we};
      h1=h0; h0=refmem[host_addr];
      if(host_ready && host_we) refmem[host_addr]=host_wdata;
      for(k=0;k<2;k=k+1) begin
        if(held[k] && (!rd_valid[k] || rd_data[8*k+:8]!==prior[8*k+:8])) $fatal(1,"stall");
        if(rd_valid[k] && rd_ready[k]) begin
          a=rd_base[11*k+:11]+reads[k];
          if(rd_data[8*k+:8]!==refmem[a] || rd_last[k] !== (reads[k]+1==rd_length[11*k+:11]))
            $fatal(1,"read %d addr %d expected %h got %h",k,a,refmem[a],rd_data[8*k+:8]);
          reads[k]=reads[k]+1;
        end
        if(wr_valid[k] && wr_ready[k]) begin
          a=wr_base[11*k+:11]+writes[k];
          refmem[a]=wr_data[8*k+:8];
          writes[k]=writes[k]+1;
        end
      end
      held=rd_valid & ~rd_ready;
      prior=rd_data;
      @(negedge clk);
    end
  endtask
  task automatic streams(input [1:0] r,w);
    begin
      for(i=0;i<2;i=i+1) begin reads[i]=0; writes[i]=0; end
      rd_start=r; wr_start=w; step(); rd_start=0; wr_start=0;
      cycles=0;
      while(|rd_active || |wr_active) begin
        if(cycles>30000) $fatal(1,"timeout");
        rd_ready=$urandom;
        wr_valid=w;
        wr_data={writes[1][7:0]^8'ha6,writes[0][7:0]^8'h52};
        // Reserve address 2047 for a continuously contending host.
        host_req=1; host_addr=2047; host_we=0;
        step(); cycles=cycles+1;
      end
      host_req=0; wr_valid=0; rd_ready=0;
      for(i=0;i<2;i=i+1) begin
        if(r[i] && reads[i]!=rd_length[11*i+:11]) $fatal(1,"short read");
        if(w[i] && (writes[i]!=wr_length[11*i+:11] || wr_count[11*i+:11]!=writes[i]))
          $fatal(1,"short write");
      end
      repeat(3) step();
    end
  endtask
  initial begin
    held=0; hvalid=0;
    repeat(3) @(negedge clk); rst_n=1;
    host_req=1; host_we=1;
    for(i=0;i<2048;i=i+1) begin
      host_addr=i; host_wdata=i^(i>>8); step();
    end
    host_req=0;
    rd_base={11'd1010,11'd0}; rd_length={11'd62,11'd2047}; streams(3,0);
    wr_base={11'd0,11'd1024}; wr_length={11'd512,11'd512};
    rd_base={11'd512,11'd1536}; rd_length={11'd512,11'd511}; streams(3,3);
    wr_base=0; wr_length=2047; streams(0,1);
    rd_base=0; rd_length=2047; streams(1,0);
    host_req=1; host_we=0;
    for(i=0;i<2048;i=i+1) begin host_addr=i; step(); end
    host_req=0; repeat(3) step();
    rd_start=3; wr_start=3;
    wr_base={11'd2047,11'd0}; wr_length={11'd2,11'd0};
    rd_base=wr_base; rd_length=wr_length; step();
    if({rd_error,wr_error,rd_done,wr_done}!==8'hff || |rd_active || |wr_active)
      $fatal(1,"invalid range accepted");
    $display("PASS segmented DMA, host, 2047-byte transfers, stalls and invalid ranges");
    $finish;
  end
endmodule

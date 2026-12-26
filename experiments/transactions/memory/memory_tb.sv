`timescale 1ns/1ps
// Two synchronized producers, one pending byte per producer. Production
// memory, reader and writer plus continuously requesting competing clients.
module memory_tb #(parameter PAGES=0);
  reg clk=0, run=0, rst_n=0, start=0, read_start=0, reading=0;
  reg [1:0] pending=0;
  reg [15:0] bytes=0;
  reg [3:0] traffic=0;
  reg [2:0] other_banks=0;
  reg enabled=1;
  wire [1:0] grant;
  wire [17:0] counts;
  wire [8:0] offset;
  wire req;
  wire [7:0] wdata;
  wire [4:0] ready, rvalid;
  wire [39:0] rdata;
  wire [10:0] addr;
  wire read_req, read_valid, read_done;
  wire [10:0] read_addr;
  wire [7:0] read_byte;
  reg consume=0;
  integer period, count, gap, pressure;
  integer issued[0:1], born[0:1], commits[0:1];
  integer cycle, misses, worst, lag, total, nread, read_cycles;
  reg [7:0] reference [0:511];
  reg stalled;
  reg [18:0] saved;

  if (PAGES) begin
    page_rx #(.N(2),.W(8)) pages(.clk(clk),.run(run),.request(pending),.bytes(bytes),
      .grant(grant),.counts(counts),.valid(req),.ready(ready[4]),.data(wdata),.offset(offset));
    assign addr = {2'b11,offset};
  end else begin
    wire valid, accept;
    wire [7:0] data;
    shared_rx #(.N(2)) log_rx(.clk(clk),.run(run),.request(pending),.bytes(bytes),
      .eop(2'b0),.error(2'b0),.grant(grant),.valid(valid),.ready(accept),.data(data));
    stream_writer writer(.clk(clk),.rst_n(rst_n),.enable(1'b1),.start(start),
      .base(11'd1536),.length(11'd512),.valid(valid),.accept_ready(accept),
      .data(data),.req(req),.ready(ready[4]),.addr(addr),.wdata(wdata));
  end
  stream_reader reader(.clk(clk),.rst_n(rst_n),.enable(1'b1),.start(read_start),
    .base(11'd1536),.length(11'd512),.req(read_req),.ready(ready[3]),.addr(read_addr),
    .rvalid(rvalid[3]),.rdata(rdata[31:24]),.valid(read_valid),.consume(consume),
    .data(read_byte),.done(read_done));
  stream_memory #(.CLIENTS(5)) memory(.clk(clk),.rst_n(rst_n),.enable(enabled),
    .cfg_we(!enabled),.cfg_routes(3'b111),
    .stream_banks({addr[10],reading ? read_addr[10] : other_banks[2],other_banks[1:0]}),
    .req({req,reading ? read_req : traffic[3],traffic[2:0]}),.we(5'b10000),
    .addr({addr[9:0],read_addr[9:0],30'b0}),.wdata({wdata,32'b0}),
    .ready(ready),.rvalid(rvalid),.rdata(rdata));

  task tick;
    #5; clk=1; #5; clk=0;
  endtask
  function [7:0] symbol(input integer lane, input integer seq);
    symbol = (seq*37 + 109*lane) & 255;
  endfunction
  task check_write;
    integer lane;
    begin
      if (stalled && (!req || {addr,wdata} !== saved)) $fatal(1,"unstable SRAM request");
      stalled=req && !ready[4];
      saved={addr,wdata};
      if (req && ready[4]) begin
        if (addr < 1536) $fatal(1,"region escape");
        if (PAGES) begin
          lane=addr[8];
          if (addr[7:0] !== commits[lane][7:0]) $fatal(1,"bad page offset");
        end else begin
          if (addr !== 1536+total) $fatal(1,"bad log offset");
          if (!(total%2) && wdata > 1) $fatal(1,"bad tag");
          lane=(total%2) ? reference[total-1] : wdata;
        end
        if (PAGES || total%2) begin
          if (wdata !== symbol(lane,commits[lane])) $fatal(1,"payload corruption");
          commits[lane]++;
        end
        reference[addr-1536]=wdata;
        total++;
      end
    end
  endtask
  initial begin
    count=PAGES ? 256 : 128;
    if (!$value$plusargs("period=%d",period)) period=16;
    if (!$value$plusargs("pressure=%d",pressure)) pressure=0;
    if (!$value$plusargs("gap=%d",gap)) gap=0;
    tick(); rst_n=1; enabled=0; tick(); enabled=1; start=1; tick(); start=0; run=1;
    // 0 idle, 1 other writer, 2 all four clients, 3 three on opposite bank.
    traffic=pressure==0 ? 0 : pressure==1 ? 4'b0100 : pressure==2 ? 15 : 14;
    other_banks=pressure==3 ? 0 : 7;
    total=0; worst=0; misses=0; stalled=0;
    for(integer i=0;i<2;i++) begin
      commits[i]=0; issued[i]=0;
    end
    for(cycle=0;cycle<count*period+100 && total<512;cycle++) begin
      enabled=gap ? (cycle%gap)!=0 : 1;
      #1;
      check_write();
      // The shifter can replace a byte on the same edge it is granted.
      for(integer i=0;i<2;i++) begin
        if (grant[i]) begin
          if (!pending[i]) $fatal(1,"phantom grant");
          lag=cycle-born[i];
          if (lag>worst) worst=lag;
        end
      end
      begin
        reg [1:0] accepted;
        accepted=grant;
        tick();
        pending=pending & ~accepted;
      end
      if (cycle%period==0 && cycle/period<count) begin
        for(integer i=0;i<2;i++) begin
          if (pending[i]) misses++;
          else begin
            pending[i]=1; born[i]=cycle;
            bytes[i*8+:8]=symbol(i,issued[i]);
            issued[i]++;
          end
        end
      end
    end
    $write("pages=%0d pressure=%0d gap=%0d period=%0d missed=%0d max_grant=%0d ",
           PAGES,pressure,gap,period,misses,worst);
    if (misses) begin $display("overload"); $finish; end
    if (total!=512 || commits[0]!=count || commits[1]!=count) $fatal(1,"short transfer");
    if (PAGES && counts !== {9'd256,9'd256}) $fatal(1,"bad committed count");
    // Leave requests asserted at capacity. No extra SRAM writes may escape.
    pending=3; enabled=1;
    repeat(12) begin tick(); if(req) $fatal(1,"overwrote full region"); end
    pending=0; run=0; traffic=0; repeat(4) tick();
    reading=1; read_start=1; tick(); read_start=0;
    nread=0;
    for(read_cycles=0;read_cycles<5000 && !read_done;read_cycles++) begin
      consume=read_cycles%11 < 8;
      #1;
      if (read_valid && consume) begin
        if (read_byte !== reference[nread]) $fatal(1,"SRAM read mismatch %d",nread);
        nread++;
      end
      tick();
    end
    if(nread!=512 || !read_done) $fatal(1,"reader timeout");
    $display("verified=%0d read_cycles=%0d",nread,read_cycles);
  end
endmodule

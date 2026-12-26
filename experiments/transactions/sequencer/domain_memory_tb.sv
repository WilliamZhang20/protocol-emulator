// Verify the external byte address space, including simultaneous local and
// remote traffic. Drive stalled requests until the bank accepts them.
`timescale 1ns/1ps
module domain_memory_tb;
  bit clk, rst_n, host_we;
  bit [4:0] req;
  bit [54:0] addr;
  bit [39:0] wdata;
  wire [4:0] ready, rvalid;
  wire [39:0] rdata;
  domain_memory dut(.*);
  always #5 clk = ~clk;

  reg [7:0] model[0:2047];
  reg [39:0] expected, issued_data;
  bit [4:0] issued;
  bit [4:0] check_read;
  integer delay_count[0:4];
  integer a, i, cycle;
  reg [4:0] sampled;
  task step;
    begin
      #1;
      if (rvalid !== check_read) $fatal(1, "response tag %b expected %b", rvalid,check_read);
      for (i=0;i<5;i=i+1) begin
        if (check_read[i] && rdata[8*i+:8] !== expected[8*i+:8])
          $fatal(1,"incorrect response for client %d", i);
        if (ready[i] && !req[i]) $fatal(1,"spurious grant");
        check_read[i] = issued[i];
        expected[8*i+:8] = issued_data[8*i+:8];
        issued[i] = ready[i] && !(i==0 ? host_we : i==2 || i==4);
        a = addr[11*i+:11];
        if (issued[i]) issued_data[8*i+:8] = model[a];
        else if (ready[i]) model[a] = wdata[8*i+:8];
        delay_count[i] = req[i] && !ready[i] ? delay_count[i]+1 : 0;
        if (delay_count[i] >= 8) $fatal(1,"starvation client %d",i);
      end
      @(posedge clk);
      #1;
      req = req & ~sampled;
      @(negedge clk);
    end
  endtask
  always @(posedge clk) sampled <= ready;
  initial begin
    repeat (3) @(negedge clk);
    rst_n=1;
    for(cycle=0;cycle<2048;cycle=cycle+1) begin
      req=1; host_we=1; addr=cycle; wdata=cycle ^ (cycle>>8);
      step();
    end
    for(cycle=0;cycle<2048;cycle=cycle+1) begin
      req=1; host_we=0; addr=cycle;
      step();
    end
    for(cycle=0;cycle<20000;cycle=cycle+1) begin
      for(i=0;i<5;i=i+1) if(!req[i]) begin
        req[i]=1;
        addr[11*i+:11]=$urandom;
        if (cycle<4096) addr[11*i+9]=cycle[11];
        wdata[8*i+:8]=$urandom;
        if(i==0) host_we=$urandom;
      end
      step();
    end
    while (req!=0 || check_read!=0 || issued!=0) step();
    $display("PASS 2048 addresses and 20000 contested cycles");
    $finish;
  end
endmodule

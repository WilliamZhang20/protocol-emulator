`timescale 1ns/1ps
module pins_tb;
  reg clk=0, rst_n=0;
  reg [7:0] ui=0, pins=0;
  wire [7:0] status, data, oe;
  tt_um_protocol_emulator dut(ui,status,pins,data,oe,1'b1,clk,rst_n);
  reg [7:0] image[0:895];
  reg [2047:0] path;
  integer i;
  integer west_bits=0, east_bits=0;
  reg [31:0] west=0, east=0, expected_west, expected_east;
  always @(negedge clk) if ($test$plusargs("integrity")) begin
    if (oe[5] && data[5] && west_bits<32) begin
      west={west[30:0],data[0]}; west_bits=west_bits+1;
    end
    if (oe[7] && data[7] && east_bits<32) begin
      east={east[30:0],data[6]}; east_bits=east_bits+1;
    end
  end
  task tick;
    begin #5; clk=1; #5; clk=0; end
  endtask
  task cmd(input [2:0] op,input [7:0] value);
    begin
      ui=value; pins[4:2]=op; pins[1]=1; repeat(4) tick();
      pins[1]=0; repeat(4) tick();
    end
  endtask
  task ctrl(input [7:0] value);
    begin cmd(0,0); cmd(1,8'h20); cmd(2,value); end
  endtask
  task addr(input [15:0] address);
    begin cmd(0,address[7:0]); cmd(1,address[15:8]); end
  endtask
  task start_dma(input [7:0] offset,input [15:0] base);
    begin
      addr({8'h20,offset}); cmd(2,base[7:0]); cmd(2,base[15:8]);
      cmd(2,3); cmd(2,0); cmd(2,1);
    end
  endtask
  task check_byte(input [7:0] expected);
    begin
      cmd(3,0);
      if (status!==expected) $fatal(1,"DMA expected %h read %h",expected,status);
    end
  endtask
  initial begin
    if (!$value$plusargs("image=%s",path)) $fatal(1,"missing image");
    $readmemh(path,image);
    repeat(6) tick(); rst_n=1; repeat(6) tick();
    ctrl(6); cmd(0,0); cmd(1,8'h10);
    for(i=0;i<896;i=i+1) begin
      cmd(2,image[i]);
      if (oe!==0) $fatal(1,"pad driven during load %d",i);
    end
    ctrl(0);
    addr(0); cmd(2,8'h82); cmd(2,8'h3c); cmd(2,8'h1f);
    addr(16'h0400); cmd(2,8'h75); cmd(2,8'h01); cmd(2,8'hfe);
    if ($test$plusargs("pages")) begin
      addr(16'h2048); cmd(2,0); cmd(2,6); cmd(2,0); cmd(2,2); cmd(2,1);
      start_dma(8'h40,16'h0400); ctrl(1); repeat(64) tick();
      addr(16'h0600); check_byte(8'h75); check_byte(8'h01); check_byte(8'hfe);
      addr(16'h0700); check_byte(8'hff); check_byte(8'hff); check_byte(8'hff);
      $display("PASS independent east RX pages");
      $finish;
    end
    start_dma(8'h08,16'h0100); start_dma(8'h48,16'h0500);
    start_dma(8'h02,16'h0000); start_dma(8'h40,16'h0400);
    if ($test$plusargs("pin_high")) pins[0]=1;
    ctrl(1);
    if ($test$plusargs("integrity")) begin
      repeat(120) tick();
      if (!$value$plusargs("west=%h",expected_west) || !$value$plusargs("east=%h",expected_east))
        $fatal(1,"missing expected integrity words");
      if ($test$plusargs("bypass")) begin
        if (west_bits!=0 || east_bits!=0 || (data & 8'he1)!==0)
          $fatal(1,"disabled integrity unit drove mesh");
        $display("PASS direct DMA with both integrity units disabled");
      end else begin
        if (west_bits!=32 || east_bits!=32 || west!==expected_west || east!==expected_east)
          $fatal(1,"integrity got %h (%d) %h (%d), expected %h %h",west,west_bits,east,east_bits,expected_west,expected_east);
        $display("PASS production integrity results %h %h",west,east);
      end
    end else begin
      repeat(10) tick();
      for(i=0;i<6;i=i+1) begin
        pins[0]=i[0]; repeat(7) tick();
        if (oe!== (i[0] ? 8'h20 : 8'h60) || data[5]!==i[0] || data[6]!==0)
          $fatal(1,"pad loopback %d data=%h oe=%h",i,data,oe);
      end
    end
    addr($test$plusargs("local") ? 16'h0100 : 16'h0500);
    check_byte(8'h82); check_byte(8'h3c); check_byte(8'h1f);
    addr($test$plusargs("local") ? 16'h0500 : 16'h0100);
    check_byte(8'h75); check_byte(8'h01); check_byte(8'hfe);
    $display("PASS both edge SRAM ports");
    // Wrong-bank and split descriptors must retire without moving bytes.
    start_dma(8'h08,16'h04a0); start_dma(8'h48,16'h00a0);
    start_dma(8'h02,16'h03ff); start_dma(8'h40,16'h0000);
    addr(16'h2001); check_byte(8'ha8);
    addr(16'h2045); check_byte(8'h28);
    addr(16'h200d); check_byte(0);
    addr(16'h204d); check_byte(0);
    $display("PASS rejected cross-bank descriptors");
    if ($test$plusargs("integrity")) $finish;
    ctrl(6); repeat(4) tick();
    if (oe!==0) $fatal(1,"hold failed");
    cmd(0,0); cmd(1,8'h10); cmd(2,0); ctrl(1);
    if (oe!==0) $fatal(1,"partial image ran");
    $display("PASS pin-only load, routed loopback, push-pull, open drain, invalidation");
    $finish;
  end
endmodule

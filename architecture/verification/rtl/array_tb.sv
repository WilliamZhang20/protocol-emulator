`timescale 1ns/1ps
module array_tb;
  reg clk=0, rst_n=0, run=0, cfg_rn=0, cfg_strobe=0;
  reg [10:0] cfg_addr;
  reg [7:0] cfg_data;
  reg [41:0] events=0;
  wire [47:0] taps, seen;
  wire [11:0] fault;
  temporal_array dut(.page_status(),.page_link(32'd0),.link_reset_n(cfg_rn),.clk(clk),.rst_n(rst_n),.run(run),.cfg_rn(cfg_rn),
    .cfg_strobe(cfg_strobe),.cfg_addr(cfg_addr),.cfg_data(cfg_data),
    .param_we(1'b0),.param_cell(4'd0),.param_data(32'd0),.events(events),.edge_inputs(12'b0),.dma_pool(),.integrity_pool(),
    .seen_clear(1'b0),.taps(taps),.seen(seen),.tx_valid(12'd0),.rx_ready(12'hfff),
    .tx_data(192'd0),.tx_ready(),.rx_valid(),.west_trailers(),.capture_words(),.frame_events(),.fault(fault));
  reg [7:0] config_bytes [0:851];
  reg [2047:0] path;
  integer i;
  task cycle;
    begin #5; clk=1; #5; clk=0; #1; end
  endtask
  initial begin
    if (!$value$plusargs("image=%s",path)) $fatal(1,"missing image");
    $readmemh(path,config_bytes);
    cycle();
    cfg_rn=1;
    for(i=0;i<852;i=i+1) begin
      cfg_addr=i[10:0]; cfg_data=config_bytes[i];
      cfg_strobe=1; cycle(); cfg_strobe=0; repeat(3) cycle();
    end
    repeat(4) cycle();
    rst_n=1; cycle(); run=1;
    if ($test$plusargs("services")) begin
      for(i=0;i<42;i=i+1) begin
        events=42'b1 << i;
        cycle();
        if (fault!==0) $fatal(1,"fault %h",fault);
        $display("%h",taps);
      end
      $finish;
    end
    for(i=0;i<24;i=i+1) begin
      events[0]=i==0 || i==12;
      cycle();
      if (fault!==0) $fatal(1,"fault %h",fault);
      $display("%h",taps);
    end
    $finish;
  end
endmodule

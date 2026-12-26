// Check the actual three-bit phase configuration in I3C image 0069.
// Compare only the PE ports, registering stop exactly as tile_shifter does.
module phase_tb;
  reg clk=0, rst_n=0, enable=0, we=0, trigger=0;
  reg [2:0] addr;
  reg [15:0] data;
  wire active, stop;
  reg done;
  always @(posedge clk) done <= rst_n && stop;
  shifter_pe #(.TILE_LINES(1),.BYTE_ONLY(1)) dut(
    .clk(clk),.rst_n(rst_n),.enable(enable),.cfg_we(we),.cfg_addr(addr),
    .cfg_data(data),.cfg_bank(2'b11),.ctx_next(1'b0),
    .lines({61'd0,1'b1,trigger,1'b0}),.active(active),.stop_pulse(stop),
    .tx_grant(1'b0),.tx_data(8'b0),.tx_eop(1'b0),.tx_err(1'b0),
    .rx_grant(1'b0),.crc_in(1'b0),.crc_ok(1'b0));
  task cycle;
    begin #1; clk=1; #1; clk=0; #1; end
  endtask
  integer mask,i,left;
  reg expected;
  initial begin
    for (mask=0;mask<4096;mask=mask+1) begin
      rst_n=0; enable=0; trigger=0; we=0; cycle();
      rst_n=1; we=1;
      for (i=1;i<=3;i=i+1) begin
        addr=i; data=(i==3)?1:2; cycle();
      end
      we=0; enable=1; left=0;
      for (i=0;i<16;i=i+1) begin
        trigger=(mask>>i)&1;
        expected=(left==1 && !trigger);
        if (left<=1 && trigger) left=3;
        else if (left>0) left=left-1;
        cycle();
        if (done!==expected || active!==(left!=0))
          $fatal(1,"mask=%h edge=%d done=%b active=%b left=%d",mask,i,done,active,left);
      end
    end
    $display("PASS 4096 trigger histories, 65536 enabled edges");
  end
endmodule

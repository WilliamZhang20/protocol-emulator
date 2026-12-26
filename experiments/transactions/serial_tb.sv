module serial_tb;
  reg clk=0, run=0, valid=0, tick=0, strobe=0, rn=1;
  reg [10:0] addr=328;
  reg [7:0] data, cfg;
  reg [3:0] timer_local;
  wire [3:0] signals;
  wire ready;
  serial_lane dut(.*);

  task cycle;
    #1; clk=1; #1; clk=0; #1;
  endtask
  task check_bit(input expected);
    if (signals !== {1'b1,expected,2'b00} || ready)
      $fatal(1, "mode %h data %h bit %b output %b",cfg,data,expected,signals);
    tick=0; cycle();
    if (signals !== {1'b1,expected,2'b00}) $fatal(1,"unstable");
    tick=1; cycle();
  endtask
  initial begin
    #1; rn=0; cycle(); rn=1; run=1;
    for (integer i=0; i<16; i++) begin
      timer_local=i; cycle();
      if (signals !== timer_local || ready) $fatal(1,"timer bypass");
    end
    for (integer mode=1; mode<64; mode+=2) begin
      run=0; cfg=mode; strobe=1; cycle(); strobe=0; run=1;
      for (integer word=0; word<256; word++) begin
        valid=1; data=word; #1;
        if (!ready || signals[2] !== cfg[5]) $fatal(1,"idle");
        cycle(); valid=0;
        if (cfg[1]) check_bit(~cfg[5]);
        for (integer bit_no=0; bit_no<8; bit_no++) check_bit(data[bit_no]);
        if (cfg[3]) check_bit(^data ^ cfg[4]);
        if (cfg[2]) check_bit(cfg[5]);
        if (signals !== {1'b0,cfg[5],2'b11}) $fatal(1,"completion");
        cycle();
      end
    end
    $display("8192 frames passed");
  end
endmodule

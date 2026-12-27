`timescale 1ns/1ps
module gate_trial;
  reg clk, reset, ena = 1;
  reg [7:0] data, io;
  wire [7:0] oe, pins, read_bus;
  wire [7:0] resolved = (oe & pins) | (~oe & io);
  integer n, record, count=0, prev=-1;
  wire [11:0] sample = record == 2 ? {8'b0,read_bus[3:0]} : {oe, resolved[7:5], resolved[0]};
  tt_um_protocol_emulator dut(.clk(clk), .rst_n(reset), .ena(ena), .ui_in(data),
    .uio_in(resolved), .uo_out(read_bus), .uio_oe(oe), .uio_out(pins));

  initial begin
    while ($fscanf(32'h80000000,"%d%d%d%d%d",n,reset,data,io,record)==5) begin
      repeat (n) begin
        clk=0; #10; clk=1; #10;
        if (record) begin
          if (^sample === 1'bx) $fatal(1,"unknown GPIO");
          if (count && sample != prev) begin
            $display("%0d %0d",count,prev);
            count=0;
          end
          prev=sample;
          count=count+1;
        end
      end
    end
    if (count) $display("%0d %0d",count,prev);
    $finish;
  end
endmodule

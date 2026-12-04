`timescale 1ns/1ps
module word_network_capture_tb;
  reg clk = 0;
  always #5 clk = ~clk;
  reg rst_n = 0;
  reg [15:0] rx_data = 0;
  reg rx_valid = 0;
  reg capture = 0;
  reg capture_match = 0;
  wire rx_ready, tap_match, tap_mismatch;
  wire [15:0] wr_data, tx_data;
  wire wr_valid, tx_valid, valid_config, cmp_match;
  wire rd_ready, st_ready, cap_ready;
  reg sampled_match, sampled_mismatch;

  word_network dut (
    .clk(clk), .rst_n(rst_n), .sel(32'h0000_0012), .valid_config(valid_config),
    .esc_match0(8'd0), .esc_match1(8'd0), .esc_byte(8'd0),
    .esc_repl0(8'd0), .esc_repl1(8'd0),
    .cmp_value(16'h0030), .cmp_mask(16'h00ff), .cmp_dynamic(1'b1),
    .cmp_capture_match(capture_match), .cmp_capture(capture),
    .split_msb_first(1'b0), .gate_open(1'b1), .cmp_match(cmp_match),
    .tap_sel(4'd2), .tap_match(tap_match), .tap_mismatch(tap_mismatch),
    .rd_data(16'd0), .rd_valid(1'b0), .rd_ready(rd_ready),
    .rx_data(rx_data), .rx_valid(rx_valid), .rx_ready(rx_ready),
    .st_data(16'd0), .st_valid(1'b0), .st_ready(st_ready),
    .cap_data(16'd0), .cap_valid(1'b0), .cap_ready(cap_ready),
    .wr_data(wr_data), .wr_valid(wr_valid), .wr_ready(1'b1),
    .tx_data(tx_data), .tx_valid(tx_valid), .tx_ready(1'b1)
  );

  task automatic send_byte(input [7:0] value, input capture_value);
    begin
      @(negedge clk);
      rx_data = {8'd0, value};
      rx_valid = 1'b1;
      capture = capture_value;
      @(posedge clk);
      if (!rx_ready) $fatal(1, "RX tap was not ready for %02x", value);
      #1 sampled_match = tap_match;
      sampled_mismatch = tap_mismatch;
      @(negedge clk);
      rx_valid = 1'b0;
      capture = 1'b0;
      @(posedge clk);
      #1;
    end
  endtask

  initial begin
    repeat (3) @(posedge clk);
    rst_n = 1'b1;
    if (!valid_config) $fatal(1, "test word-network configuration is invalid");
    send_byte(8'hA6, 1'b1);
    send_byte(8'hA6, 1'b0);
    if (!sampled_match) $fatal(1, "captured value did not match a later word");
    send_byte(8'h59, 1'b0);
    if (!sampled_mismatch) $fatal(1, "different later word did not mismatch");
    capture_match = 1'b1;
    send_byte(8'h5a, 1'b1);
    if (!sampled_match) $fatal(1, "one-shot capture_match did not accept the learned word");
    send_byte(8'h5a, 1'b0);
    if (!sampled_match) $fatal(1, "capture_match did not compare against the learned value");
    send_byte(8'h5b, 1'b0);
    if (!sampled_mismatch) $fatal(1, "capture_match weakened later comparisons");
    $display("PASS generic word capture and compare");
    $finish;
  end
endmodule

// Isolated RTL bench. Host initialization, then two contending readers.
// Both cross banks. The second ends at the exclusive address 2048.
module reader_data_tb;
  reg clk=0, rst_n=0, start=0, host_req=0;
  reg [10:0] addr=0;
  wire ready, done1, done2;
  integer i, cycle, n1=0, n2=0;
  reg seen1=0, seen2=0;
  function automatic [7:0] pattern(input integer a);
    pattern = (a * 37 + (a >> 8) * 29 + 13) & 255;
  endfunction
  mesh_soc dut(
    .clk(clk), .rst_n(rst_n), .mesh_hold(1'b0), .run_req(1'b1),
    .host_req(host_req), .host_we(1'b1), .host_addr(addr), .host_wdata(pattern(addr)),
    .host_ready(ready), .pk_pop(1'b0),
    .rd_start(start), .rd2_start(start), .wr_start(1'b0), .wr2_start(1'b0),
    .rd_base(11'd512), .rd_length(11'd1518), .rd_done(done1),
    .rd2_base(11'd999), .rd2_length(11'd1049), .rd2_done(done2));

  always #5 clk=~clk;
  initial begin #300000; $fatal(1,"timeout"); end
  initial begin
    repeat (4) @(negedge clk);
    rst_n=1;
    for (i=512;i<2048;i=i+1) begin
      @(negedge clk); addr=i; host_req=1;
      do @(posedge clk); while (!ready);
    end
    @(negedge clk); host_req=0; start=1;
    @(negedge clk); start=0;
    for (cycle=0;cycle<12000;cycle=cycle+1) begin
      @(posedge clk);
      if (dut.m_rd_valid && dut.m_rd_ready) begin
        if (n1>=1518 || dut.m_rd_data[8:0] !== {n1==1517,pattern(512+n1)})
          $fatal(1,"reader 1 mismatch at %0d", n1);
        n1=n1+1;
      end
      if (dut.m_rd2_valid && dut.m_rd2_ready) begin
        if (n2>=1049 || dut.m_rd2_data !== {n2==1048,pattern(999+n2)})
          $fatal(1,"reader 2 mismatch at %0d", n2);
        n2=n2+1;
      end
      if (done1) seen1=1;
      if (done2) seen2=1;
    end
    if (!seen1 || !seen2 || n1!=1518 || n2!=1049) $fatal(1,"incomplete");
    $display("PASS two stalled readers including data and end tags");
    $finish;
  end
endmodule

// Score a queue with the same public pop and sticky-overrun contract as the tile.
module queue_tb;
  reg clk=0, rst_n=0, run=0, is_rx=0, rx_req=0, rx_pop=0;
  reg [7:0] rx_byte;
  wire host_valid;
  reg rx_full, rx_over;
  reg [7:0] rx_hold;
  `include "queue4.v.in"

  reg [7:0] model [0:63];
  integer rd, wr;
  reg overflow;
  task step;
    #1;
    if (!rst_n || !run) begin
      rd=0; wr=0; overflow=0;
    end else begin
      if (rx_full !== (rd != wr) || rx_over !== overflow)
        $fatal(1,"bad queue status");
      if (rd != wr && rx_hold !== model[rd]) $fatal(1,"out of order");
      if (rx_pop && rd != wr) rd++;
      if (rx_req && !is_rx) begin
        if (wr-rd == 4) overflow=1;
        else begin model[wr]=rx_byte; wr++; end
      end
    end
    clk=1; #1; clk=0;
  endtask
  initial begin
    step(); rst_n=1;
    for (integer trial=0; trial<1024; trial++) begin
      run=0; step(); run=1;
      for (integer i=0; i<60; i++) begin
        {rx_pop, rx_req, is_rx, rx_byte}=$urandom;
        step();
      end
      rx_req=0; rx_pop=1;
      repeat(5) step();
    end
    $display("1024 queue traces passed");
  end
endmodule

// Standalone RTL check using the continuously valid mesh stub in throughput.sh.
// Every primary byte ends a packet. Both writers contend with the host.
module packet_accounting_tb;
  reg clk=0, rst_n=0, start=0, start2=0, pop=0, host=0;
  wire [10:0] packet_end, written;
  wire [2:0] num;
  wire overflow, error;
  mesh_soc dut(
    .clk(clk), .rst_n(rst_n), .mesh_hold(1'b0), .run_req(1'b1),
    .host_req(host), .host_we(1'b1), .host_addr(11'd0), .host_wdata(8'd0),
    .pk_pop(pop), .pk_end(packet_end), .pk_count(num), .pk_err(error),
    .pk_overflow(overflow), .wr_count(written),
    .rd_start(1'b0), .rd2_start(1'b0), .wr_start(start), .wr2_start(start2),
    .wr_base(11'd32), .wr_length(11'd1518), .wr2_base(11'd32), .wr2_length(11'd1518));

  integer cycle, n=0, i, accepted=0, grants=0, carried=0;
  reg [10:0] queue [0:3];
  reg lost=0;
  reg [2:0] restarts=0;
  reg [15:0] randbits=16'h1234;
  always #5 clk=~clk;
  initial begin
    repeat (3) @(negedge clk);
    rst_n=1;
    for (cycle=0; cycle<7000; cycle=cycle+1) begin
      randbits = {randbits[14:0], ^(randbits & 16'hb400)};
      start2 = cycle == 0;
      start = cycle <= 2 || (cycle < 3000 && randbits[4:0] == 0);
      pop = randbits[5] || cycle > 6500;
      host = randbits[6];
      @(posedge clk);
      if (start) begin
        accepted=0;
        grants=0;
        lost=0;
        n=0;
      end else begin
        if (dut.wr_req && dut.m_ready[2]) grants=grants+1;
        if (dut.m_wr_ready) begin
          accepted=accepted+1;
          if (n < 4) begin
            queue[n]=accepted[10:0];
            n=n+1;
          end else if (!pop) lost=1;
        end
        // A full queue rejects a push even on a simultaneous pop.
        if (pop && num != 0) begin
          for (i=0; i<n-1; i=i+1) queue[i]=queue[i+1];
          n=n-1;
        end
      end
      @(negedge clk);
      if (start) begin
        carried=dut.wr_queued;
        restarts[carried]=1;
      end
      if (num !== n[2:0] || packet_end !== (n ? queue[0] : 11'd0) ||
          overflow !== lost || error !== 0 || written !== grants[10:0])
        $fatal(1,"packet mismatch at cycle %0d",cycle);
    end
    if (restarts != 7 || !grants || grants != accepted + carried) $fatal(1,"incomplete coverage %b %d %d",restarts,grants,accepted);
    $display("PASS packet accounting including starts at all three occupancies");
    $finish;
  end
endmodule

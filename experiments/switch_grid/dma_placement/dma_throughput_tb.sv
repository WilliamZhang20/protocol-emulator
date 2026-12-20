// Standalone RTL microbenchmark. The mesh stub never stalls either endpoint.
// Count reads at the mesh and writes on SRAM grants, including startup.
module dma_throughput_tb #(parameter READ_CYCLES = 515);
  reg clk = 0, rst_n = 0, rd, rd2, wr, wr2;
  reg [10:0] base2;
  mesh_soc dut(
    .clk(clk), .rst_n(rst_n), .mesh_hold(1'b0), .run_req(1'b1),
    .host_req(1'b0), .host_we(1'b0), .host_addr(11'd0), .host_wdata(8'd0), .pk_pop(1'b0),
    .rd_start(rd), .rd2_start(rd2), .wr_start(wr), .wr2_start(wr2),
    .rd_base(11'd0), .wr_base(11'd0), .rd2_base(base2), .wr2_base(base2),
    .rd_length(11'd256), .rd2_length(11'd256), .wr_length(11'd256), .wr2_length(11'd256));

  task automatic measure(input bit writing, dual, shared_bank, input integer expected);
    integer n, first, second;
    begin
      rst_n = 0;
      #1; clk = 1; #1; clk = 0;
      rst_n = 1;
      base2 = shared_bank ? 11'd512 : 11'd1024;
      first = 0;
      second = 0;
      for (n=0; n<expected; n=n+1) begin
        rd = !writing && n==0;
        wr = writing && n==0;
        rd2 = rd && dual;
        wr2 = wr && dual;
        #1;
        if (writing ? dut.m_ready[2] : dut.m_rd_valid) first++;
        if (writing ? dut.m_ready[4] : dut.m_rd2_valid) begin
          if (!writing && dut.m_rd2_data[8] !== (second==255))
            $fatal(1,"Bad DMA2 end tag at byte %0d", second);
          second++;
        end
        if (first==256 && second==(dual ? 256 : 0) && n+1!=expected)
          $fatal(1,"Unexpected early completion at cycle %0d", n+1);
        clk = 1; #1; clk = 0;
      end
      if (first!=256 || second!=(dual ? 256 : 0))
        $fatal(1,"Transfer counts %0d / %0d after %0d cycles", first, second, expected);
      $display("PASS write=%b dual=%b shared=%b bytes=%0d cycles=%0d",
               writing, dual, shared_bank, first+second, expected);
    end
  endtask
  initial begin
    measure(0,0,0,READ_CYCLES);
    measure(0,1,0,READ_CYCLES);
    measure(0,1,1,516);
    measure(1,0,0,258);
    measure(1,1,0,258);
    measure(1,1,1,514);
    $finish;
  end
endmodule

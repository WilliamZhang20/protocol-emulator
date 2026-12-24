// Standalone RTL wiring test. Drive the registered shifter outputs independently.
module edge_links_tb;
  reg clk=0, rst_n=0, we=0, strobe=0;
  reg [15:0] data=0;
  reg [7:0] cfg=0;
  reg [14:0] absorb, bits, emit;
  wire [3:0] tail, ok;
  mesh dut(.clk(clk), .rst_n(rst_n), .run_req(1'b1), .param_we(we),
    .param_cell(4'd6), .param_addr(3'd6), .param_data(data),
    .cfg_strobe(strobe), .cfg_addr(11'd442), .cfg_data(cfg), .cfg_rn(rst_n));
  assign tail = {dut.cells[13].shifter.tail_in, dut.cells[10].shifter.tail_in,
                 dut.cells[9].shifter.tail_in, dut.cells[7].shifter.tail_in};
  assign ok = {dut.cells[13].shifter.ok_in, dut.cells[10].shifter.ok_in,
               dut.cells[9].shifter.ok_in, dut.cells[7].shifter.ok_in};
  task tick;
    begin #1 clk=1; #1 clk=0; #1; end
  endtask
  integer p, i, k, mode;
  reg [3:0] active;
  initial begin
    tick; rst_n=1; repeat(9) tick;
    force dut.crc_absorb=absorb;
    force dut.crc_bit=bits;
    force dut.crc_emit=emit;
    force dut.crc_tail=15'h40;
    force dut.crc_ok=0;
    for (mode=0; mode<4; mode=mode+1) begin
      cfg=mode<<6; strobe=1; #1; strobe=0;
      for (p=0; p<4; p=p+1) begin
        data=(p<<12)|16'hcf; we=1; tick; we=0;
        k=p==0 ? 7 : p==1 ? 9 : p==2 ? 10 : 13;
        active=mode==3 ? (1<<p) : 0;
        for (i=0; i<4096; i=i+1) begin
          {absorb[13],absorb[10],absorb[9],absorb[7],
           bits[13],bits[10],bits[9],bits[7],
           emit[13],emit[10],emit[9],emit[7]}=i;
          #1;
          if (dut.crc_events !== {absorb[k],bits[k],emit[k]} ||
              tail !== active || ok !== ~active) $fatal(1,"mode %d port %d vector %d",mode,p,i);
        end
      end
    end
    $display("PASS 65536 CRC link combinations");
    $finish;
  end
endmodule

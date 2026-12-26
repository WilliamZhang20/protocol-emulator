// Abstract the SRAM contents. The directed/randomized test checks data,
// while this harness proves arbitration, tags and progress for all traffic.
module sram_wrapper #(parameter PIN_REG=1)(
  input wire clk, enable, write_enable, read_enable,
  input wire [9:0] address, input wire [7:0] write_data, write_mask,
  output wire [7:0] read_data
);
  assign read_data = 0;
endmodule

module domain_formal(input wire clk, rst_n, host_we,
                     input wire [4:0] req, input wire [54:0] addr);
  wire [4:0] ready, rvalid;
  domain_memory dut(.clk(clk),.rst_n(rst_n),.host_we(host_we),
      .req(req),.addr(addr),.wdata(40'd0),.ready(ready),.rvalid(rvalid));
  wire [4:0] writes = {4'b1010,host_we};
  reg past_valid = 0;
  reg [4:0] outstanding, due;
  wire [4:0] bank;
  initial assume(!rst_n);
  always @(posedge clk) begin
    past_valid <= 1;
    outstanding <= rst_n ? ready & ~writes : 0;
    due <= rst_n ? outstanding : 0;
    if (past_valid) assert(rvalid == due);
    assert(!(ready & ~req));
    assert($onehot0(ready & bank));
    assert($onehot0(ready & ~bank));
    if (!rst_n) assert(ready == 0);
  end
  for (genvar i=0; i<5; i=i+1) begin: client
    assign bank[i] = addr[11*i+9];
    reg [3:0] waited;
    always @(posedge clk) begin
      if (!rst_n || !req[i] || ready[i]) waited <= 0;
      else waited <= waited + 1;
      if (past_valid && rst_n && $past(rst_n && req[i] && !ready[i])) begin
        assume(req[i]);
        assume(bank[i] == $past(bank[i]));
      end
      if (past_valid) assert(waited < 8);
    end
  end
endmodule

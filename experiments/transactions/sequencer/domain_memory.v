`default_nettype none
// Logical address bit 9 picks the physical bank. The lower half of each
// 1 KiB region is near DMA pair 0, the upper half near pair 1.
// A bank accepts one host, local read, local write or remote operation.
// Only the remote reader can receive a read response on the bridge.
module domain_memory(
  input wire clk, rst_n,
  input wire [4:0] req,
  input wire host_we,
  input wire [54:0] addr,
  input wire [39:0] wdata,
  output wire [4:0] ready, rvalid,
  output wire [39:0] rdata
);
  wire [9:0] row [0:4];
  wire [4:0] bank;
  for (genvar c=0; c<5; c=c+1) begin: decode
    assign bank[c] = addr[11*c+9];
    assign row[c] = {addr[11*c+10],addr[11*c+:9]};
  end

  wire [4:0] accepted [0:1], returned [0:1];
  wire [7:0] data [0:1];
  for (genvar d=0; d<2; d=d+1) begin: domain
    localparam R=1+2*d, W=R+1, RR=3-2*d, RW=RR+1;
    wire [4:0] pending = req & (d==1 ? bank : ~bank);
    wire [3:0] grant, valid;
    // Alternate remote clients on successful service, even under local load.
    reg prefer_write;
    wire write_remote = pending[RW] && (!pending[RR] || prefer_write);
    always @(posedge clk)
      if (!rst_n) prefer_write <= 0;
      else if (grant[3]) prefer_write <= !write_remote;

    wire [9:0] bridge_row = write_remote ? row[RW] : row[RR];
    stream_bank #(.CLIENTS(4)) bank_ram(
      .clk(clk), .rst_n(rst_n), .enable(1'b1),
      .req({pending[RR] | pending[RW], pending[W], pending[R], pending[0]}),
      .we({write_remote, 2'b10, host_we}),
      .addr({bridge_row, row[W], row[R], row[0]}),
      .wdata({wdata[8*RW+:8], wdata[8*W+:8], 8'b0, wdata[7:0]}),
      .ready(grant), .rvalid(valid), .rdata(data[d]));
    assign accepted[d][0] = grant[0];
    assign accepted[d][R] = grant[1];
    assign accepted[d][W] = grant[2];
    assign accepted[d][RR] = grant[3] && !write_remote;
    assign accepted[d][RW] = grant[3] && write_remote;
    assign returned[d][0] = valid[0];
    assign returned[d][R] = valid[1];
    assign returned[d][W] = 0;
    assign returned[d][RR] = valid[3];
    assign returned[d][RW] = 0;
  end
  assign ready = accepted[0] | accepted[1];
  assign rvalid = returned[0] | returned[1];
  for (genvar i=0; i<5; i=i+1) begin: response
    assign rdata[8*i+:8] = returned[1][i] ? data[1] : data[0];
  end
endmodule
`default_nettype wire

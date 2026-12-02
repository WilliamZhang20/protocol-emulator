`default_nettype none
// =============================================================================
// stream_bank: one 1024 x 8 SRAM bank shared by three clients.
//
// One request is accepted per clock, round-robin starting after the last
// client served. A write completes on acceptance; a read returns rvalid and
// rdata two clocks later (the SRAM's pins are registered, sram_wrapper).
// Contents are not reset.
// =============================================================================
module stream_bank (
  input  wire        clk,
  input  wire        rst_n,
  input  wire        enable,
  input  wire [2:0]  req,
  input  wire [2:0]  we,
  input  wire [29:0] addr,     // client k at [10k +: 10]
  input  wire [23:0] wdata,    // client k at [8k +: 8]
  output reg  [2:0]  ready,    // the accepted client (one-hot or zero)
  output reg  [2:0]  rvalid,
  output wire [7:0]  rdata
);
  // Round-robin choice: the first requester at or after next_priority.
  reg [1:0] next_priority;
  reg [1:0] choice;
  reg       found;
  integer   k, candidate;
  always @* begin
    ready  = 3'd0;
    choice = 2'd0;
    found  = 1'b0;
    for (k = 0; k < 3; k = k + 1) begin
      candidate = {30'b0, next_priority} + k;
      if (candidate >= 3) candidate = candidate - 3;
      if (!found && req[candidate] && enable && rst_n) begin
        ready[candidate] = 1'b1;
        choice = candidate[1:0];
        found  = 1'b1;
      end
    end
  end

  wire [9:0] sel_addr  = choice == 2'd0 ? addr[9:0]  : choice == 2'd1 ? addr[19:10]  : addr[29:20];
  wire [7:0] sel_wdata = choice == 2'd0 ? wdata[7:0] : choice == 2'd1 ? wdata[15:8]  : wdata[23:16];
  wire       sel_we    = |(ready & we);

  sram_wrapper #(.PIN_REG(1)) ram(
    .clk(clk), .enable(|ready), .write_enable(sel_we), .read_enable(!sel_we),
    .address(sel_addr), .write_data(sel_wdata), .write_mask(8'hff), .read_data(rdata));

  reg [2:0] issued;    // reads accepted last clock
  always @(posedge clk)
    if (!rst_n) begin
      next_priority <= 2'd0;
      rvalid        <= 3'd0;
      issued        <= 3'd0;
    end else begin
      issued <= ready & ~we;
      rvalid <= issued;
      if (|ready) next_priority <= choice == 2'd2 ? 2'd0 : choice + 2'd1;
    end
endmodule
`default_nettype wire

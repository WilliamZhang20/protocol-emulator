`default_nettype none
// =============================================================================
// stream_bank: one 1024 x 8 SRAM bank shared by multiple clients.
//
// One request is accepted per clock, round-robin starting after the last
// client served. A write completes on acceptance; a read returns rvalid and
// rdata two clocks later (the SRAM's pins are registered, sram_wrapper).
// Contents are not reset.
// =============================================================================
module stream_bank #(parameter CLIENTS = 3) (
  input  wire        clk,
  input  wire        rst_n,
  input  wire        enable,
  input  wire [CLIENTS-1:0]  req,
  input  wire [CLIENTS-1:0]  we,
  input  wire [10*CLIENTS-1:0] addr,     // client k at [10k +: 10]
  input  wire [8*CLIENTS-1:0] wdata,    // client k at [8k +: 8]
  output reg  [CLIENTS-1:0]  ready,    // the accepted client (one-hot or zero)
  output reg  [CLIENTS-1:0]  rvalid,
  output wire [7:0]  rdata
);
  // Round-robin choice: the first requester at or after next_priority.
  localparam INDEX = $clog2(CLIENTS);
  reg [INDEX-1:0] next_priority;
  reg [INDEX-1:0] choice;
  reg       found;
  integer   k, candidate;
  always @* begin
    ready  = '0;
    choice = '0;
    found  = 1'b0;
    for (k = 0; k < CLIENTS; k = k + 1) begin
      candidate = integer'(next_priority) + k;
      if (candidate >= CLIENTS) candidate = candidate - CLIENTS;
      if (!found && req[candidate] && enable && rst_n) begin
        ready[candidate] = 1'b1;
        choice = candidate[INDEX-1:0];
        found  = 1'b1;
      end
    end
  end

  reg [9:0] sel_addr;
  reg [7:0] sel_wdata;
  always @* begin
    sel_addr = 0;
    sel_wdata = 0;
    for (integer client = 0; client < CLIENTS; client = client + 1) begin
      sel_addr = sel_addr | (addr[10*client +: 10] & {10{ready[client]}});
      sel_wdata = sel_wdata | (wdata[8*client +: 8] & {8{ready[client]}});
    end
  end
  wire       sel_we    = |(ready & we);

  sram_wrapper #(.PIN_REG(1)) ram(
    .clk(clk), .enable(|ready), .write_enable(sel_we), .read_enable(!sel_we),
    .address(sel_addr), .write_data(sel_wdata), .write_mask(8'hff), .read_data(rdata));

  reg [CLIENTS-1:0] issued;    // reads accepted last clock
  always @(posedge clk)
    if (!rst_n) begin
      next_priority <= '0;
      rvalid        <= '0;
      issued        <= '0;
    end else begin
      issued <= ready & ~we;
      rvalid <= issued;
      if (|ready) next_priority <= choice == INDEX'(CLIENTS-1) ? '0 : choice + 1'b1;
    end
endmodule
`default_nettype wire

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
  output wire [CLIENTS-1:0]  ready,    // the accepted client (one-hot or zero)
  output reg  [CLIENTS-1:0]  rvalid,
  output wire [7:0]  rdata
);
  // A thermometer mask marks clients strictly above the last grant.
  // Fall back to the whole vector on wrap. Both priority encoders use
  // fixed bit positions, including for non-power-of-two client counts.
  reg [CLIENTS-1:0] after_grant;
  wire [CLIENTS-1:0] upper = req & after_grant;
  wire [CLIENTS-1:0] first = req & -req;
  wire [CLIENTS-1:0] next_upper = upper & -upper;
  assign ready = (enable && rst_n) ? (|upper ? next_upper : first) : '0;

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
      after_grant <= '0;
      rvalid        <= '0;
      issued        <= '0;
    end else begin
      issued <= ready & ~we;
      rvalid <= issued;
      if (|ready)
        for (integer k = 0; k < CLIENTS; k = k + 1)
          after_grant[k] <= |(ready & ((CLIENTS'(1) << k) - 1'b1));
    end
endmodule
`default_nettype wire

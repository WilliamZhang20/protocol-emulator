`default_nettype none
// =============================================================================
// stream_memory: the two SRAM banks and their three clients.
//
// Clients: 0 host, 1 stream reader, 2 stream writer. Each bank serves one
// client per clock, round-robin (stream_bank). The host's bank is a route
// register written while the memory is disarmed (enable low); the reader
// and writer pick their bank per request (stream_banks: 0 bank 0, 1 bank 1),
// so a stream can cross from one bank to the other.
//
// Requests hold their address and data until ready. A read returns rvalid
// and rdata two clocks after it is accepted (the SRAM pins are registered),
// with no backpressure.
// =============================================================================
module stream_memory (
  input  wire        clk,
  input  wire        rst_n,
  input  wire        enable,
  input  wire        cfg_we,          // write cfg_routes (while disarmed)
  input  wire [2:0]  cfg_routes,      // [0]: the host's bank
  input  wire [1:0]  stream_banks,    // {writer, reader} bank of the current request
  input  wire [2:0]  req,
  input  wire [2:0]  we,
  input  wire [29:0] addr,            // client k at [10k +: 10]
  input  wire [23:0] wdata,           // client k at [8k +: 8]
  output wire [2:0]  ready,
  output wire [2:0]  rvalid,
  output wire [23:0] rdata
);
  reg [2:0] routes;
  always @(posedge clk)
    if (!rst_n)                 routes <= 3'd0;
    else if (!enable && cfg_we) routes <= cfg_routes;

  // Which clients request which bank.
  wire [2:0] to_bank1 = {stream_banks[1], stream_banks[0], routes[0]};
  wire [2:0] ready0, ready1, valid0, valid1;
  wire [7:0] data0, data1;

  stream_bank bank0(
    .clk(clk), .rst_n(rst_n), .enable(enable),
    .req(req & ~to_bank1), .we(we), .addr(addr), .wdata(wdata),
    .ready(ready0), .rvalid(valid0), .rdata(data0));
  stream_bank bank1(
    .clk(clk), .rst_n(rst_n), .enable(enable),
    .req(req & to_bank1), .we(we), .addr(addr), .wdata(wdata),
    .ready(ready1), .rvalid(valid1), .rdata(data1));

  assign ready  = ready0 | ready1;
  assign rvalid = valid0 | valid1;
  assign rdata  = {valid1[2] ? data1 : data0,
                   valid1[1] ? data1 : data0,
                   valid1[0] ? data1 : data0};
endmodule
`default_nettype wire

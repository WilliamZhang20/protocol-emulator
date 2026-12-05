`default_nettype none
// =============================================================================
// io_pe: the I/O cell. Watches the eight chip pins and raises up to four
// registered events, one per output.
//
// Each output k is configured by cfg[10k +: 10]:
//   [2:0]  pin       the pin it watches
//   [4:3]  mode      0 the pin's level, 1 its rise, 2 its fall,
//                    3 host event pin[1:0] (a one-clock pulse the host fires
//                      before or between transactions)
//   [7:5]  qual_pin  a second pin that must be at a given level ...
//   [8]    qual_en   ... when enabled ...
//   [9]    qual_pol  ... and the level it must not be (0: must be high)
// Examples: I2C START = SDA fall while SCL high; SPI SCK edge while CS low.
//
// The pins pass through two synchroniser flops (sync); edges compare sync
// with the flop after it (prev). Pin drive is not here: the mesh drives
// pads from this cell's sinks.
// =============================================================================
module io_pe (
  input  wire        clk,
  input  wire        run,
  input  wire [7:0]  pins,
  input  wire [39:0] cfg,
  input  wire [3:0]  host_ev,
  output reg  [3:0]  out
);
  reg [7:0] meta, sync, prev;
  always @(posedge clk) begin
    meta <= pins;
    sync <= meta;
    prev <= sync;
  end

  genvar k;
  generate for (k = 0; k < 4; k = k + 1) begin : event_
    wire [9:0] c        = cfg[10*k +: 10];
    wire [2:0] pin      = c[2:0];
    wire [1:0] mode     = c[4:3];
    wire [2:0] qual_pin = c[7:5];
    wire       qual_en  = c[8];
    wire       qual_pol = c[9];

    reg fired;
    always @(*) begin
      case (mode)
        2'd0:    fired =  sync[pin];
        2'd1:    fired =  sync[pin] && !prev[pin];
        2'd2:    fired = !sync[pin] &&  prev[pin];
        default: fired = host_ev[pin[1:0]] === 1'b1;
      endcase
    end
    wire qualified = !qual_en || sync[qual_pin] == !qual_pol;

    always @(posedge clk) out[k] <= run && fired && qualified;
  end endgenerate
endmodule
`default_nettype wire

`default_nettype none
// =============================================================================
// tile_timer: a timer/counter cell as one self-contained block
// (HARD_MACROS.md).
//
// Sinks: 0 start, 1 stop, 2 aux. Locals: tick, level, rise, fall (counter
// mode, mode bit 2: level, tick). The timer loads first/period/mode/phase
// from the configuration while the mesh loads; a host write of parameter
// register 0 sets the counter's limit.
// =============================================================================
module tile_timer #(parameter RESYNC = 2) (
  input  wire        clk,
  input  wire        rst_n,
  input  wire        run,
  input  wire        loaded,
  // configuration
  input  wire        cfg_strobe,
  input  wire        cfg_sel,
  input  wire [5:0]  cfg_byte,
  input  wire [7:0]  cfg_data,
  input  wire        cfg_rn,
  // parameter port (param_here: the write addresses this cell)
  input  wire        param_here,
  input  wire [2:0]  param_addr,
  input  wire [15:0] param_data,
  // fabric
  input  wire [59:0] source,
  input  wire        narrow,
  output wire [3:0]  locals,
  input  wire        seen_clear,
  output reg  [3:0]  seen
);
  wire [511:0] cc;
  cell_config #(.KIND(1)) config_(
    .strobe(cfg_strobe), .sel(cfg_sel), .byte_(cfg_byte), .data(cfg_data),
    .rn(cfg_rn), .cc(cc));
  wire [143:0] pe_cfg = cc[368 +: 144];

  wire [5:0] s;
  sink_mux #(.SINKS(6), .USED(3)) sinks(.sel(cc[192 +: 48]), .narrow(narrow), .source(source), .sinks(s));

  wire        tick, running, configured, level, rise, fall;
  wire [15:0] captured;
  wire        live_we = loaded && param_here && param_addr == 3'd0;
  timer_pe #(.LIVE(0), .RESYNC(RESYNC)) core(
    .clk(clk), .rst_n(rst_n), .arm(run),
    .cfg_we(!loaded), .cfg_first(pe_cfg[15:0]), .cfg_period(pe_cfg[31:16]),
    .mode(pe_cfg[47:32]), .phase(pe_cfg[63:48]),
    .live_we(live_we), .live_first(param_data), .live_period(16'd1),
    .start(s[0]), .stop(s[1]), .aux(s[2]),
    .tick(tick), .running(running), .configured(configured),
    .level(level), .rise(rise), .fall(fall), .captured(captured));
  assign locals = pe_cfg[34] ? {2'b0, tick, level} : {fall, rise, level, tick};

  always @(posedge clk)
    if (!run || seen_clear) seen <= 4'd0;
    else                    seen <= seen | locals;
endmodule
`default_nettype wire

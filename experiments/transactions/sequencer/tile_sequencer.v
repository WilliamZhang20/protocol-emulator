`default_nettype none
// One site has a clock and a framed serial datapath. Queues and host
// mailboxes live at the adjacent stream adapter, outside the PE.
module tile_sequencer #(parameter TIMER = 1, SERIAL = 1) (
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
  output reg  [3:0]  seen,
  // word network
  input  wire        is_tx,
  input  wire        wn_tx_valid,
  input  wire [8:0]  wn_tx,          // {eop, byte}
  input  wire        wn_rx_ready,
  output wire        tx_req,
  output wire        rx_req,
  output wire [7:0]  rx_byte,
  output wire        rx_eop,
  output wire        rx_err,
  // CRC link
  input  wire        crc_tail,
  input  wire        crc_ok,
  output wire        crc_absorb,
  output wire        crc_bit,
  output wire        crc_emit
);
  wire [511:0] cc;
  cell_config #(.KIND(2)) config_(
    .strobe(cfg_strobe), .sel(cfg_sel), .byte_(cfg_byte), .data(cfg_data),
    .rn(cfg_rn), .cc(cc));

  wire [5:0] s;
  sink_mux #(.SINKS(6)) sinks(.sel(cc[192 +: 48]), .narrow(narrow), .source(source), .sinks(s));

  wire [10:0] address = {5'd0,cfg_byte};
  wire write_cfg = cfg_strobe && cfg_sel;
  wire [31:0] timing_cfg, correction;
  wire [31:0] timing = TIMER ? timing_cfg : timing_cfg & 32'h00ff00ff;
  wire [7:0] control;
  config_block #(.BASE(20), .BYTES(4)) intervals(
    .strobe(write_cfg), .rn(cfg_rn), .addr(address), .data(cfg_data), .q(timing_cfg));
  config_block #(.BASE(28), .MASK(8'h03)) operation(
    .strobe(write_cfg), .rn(cfg_rn), .addr(address), .data(cfg_data), .q(control));

  wire [95:0] format_words;
  config_block #(.BASE(46), .BYTES(12), .MASK(96'h3fff_ffff_ffff_ffff_1182_0000)) format_cfg(
    .strobe(write_cfg), .rn(cfg_rn), .addr(address), .data(cfg_data), .q(format_words));
  wire [15:0] burst_cfg = format_words[63:48];
  wire replay_mode = burst_cfg[14] && !burst_cfg[13] && !burst_cfg[5]
                     && burst_cfg[12:7] == 6'd3;
  assign correction = format_words[63:32];
  wire timer_only = !SERIAL || (TIMER && control[0]);
  wire serial_run = run && !timer_only;
  wire [2:0] mode = timer_only ? correction[2:0] : 3'd0;
  wire [3:0] serial_out;
  wire tick, level, rise, fall;
  // Counter mode owns the idle transmitter's data register for live limits.
  wire [15:0] saved_limit;
  wire limit_we = loaded && param_here && param_addr == 0 && mode[2] && run;
  reg use_limit;
  always @(posedge clk)
    if (!rst_n || !loaded) use_limit <= 0;
    else if (limit_we) use_limit <= 1;
  local_clock clock_unit(
    .clk(clk), .rst_n(rst_n), .run(run),
    .first(use_limit ? saved_limit : timing[15:0]), .period(timing[31:16]),
    .mode(mode), .near_phase(correction[15:8]), .far_phase(correction[23:16]),
    .boundary(correction[31:24]), .limit_we(limit_we), .limit_data(param_data),
    .start(!timer_only && control[1] ? serial_out[3] : s[0]),
    .stop(timer_only ? s[1] : serial_out[1]), .aux(timer_only && s[2]),
    .tick(tick), .level(level), .rise(rise), .fall(fall));
  wire shift_step = |timing[15:0] ? tick : s[1];
  wire [3:0] timer_out = mode[2] ? {2'b0,tick,level} : {fall,rise,level,tick};
  assign locals = timer_only ? timer_out : serial_out;

  // Fabric lines: 1 start, 2 shift, 3 abort, 4 sample; levels 33 in,
  // 34 burst end.
  wire [63:0] lines = {29'b0, s[5], s[4], 1'b0, 27'b0, s[2], s[3], shift_step, s[0], 1'b0};

  if (!SERIAL) begin: timer_site
    reg [15:0] limit;
    always @(posedge clk)
      if (limit_we) limit <= param_data;
    assign saved_limit = limit;
    assign serial_out = 0;
    assign {tx_req,rx_req,rx_byte,rx_eop,rx_err,crc_absorb,crc_bit,crc_emit} = 15'b0;
  end else begin: serial_site
    wire transactional = replay_mode && is_tx;
    wire request, issue, consume;
    wire tx_grant = transactional ? issue : wn_tx_valid;
    assign tx_req = transactional ? consume : request;
    wire rx_grant = rx_req && wn_rx_ready;

    wire        word, stop, out, active, pulls;
    replay guard(
        .clk(clk), .enabled(rst_n && serial_run && transactional), .valid(wn_tx_valid),
        .launch(request), .retry(lines[3]), .commit(stop),
        .issue(issue), .consume(consume));

    wire [15:0] rx_data, status;
    shifter_pe #(.TILE_LINES(1), .BYTE_ONLY(0)) core(
      .clk(clk), .rst_n(rst_n), .enable(serial_run),
      .format_words(format_words), .stored_word(saved_limit), .cfg_we(limit_we || (!timer_only && loaded && param_here)), .cfg_addr(param_addr), .cfg_data(param_data),
      .cfg_bank(2'b11), .ctx_next(1'b0),
      .lines(lines), .out(out), .active(active), .word_pulse(word), .stop_pulse(stop),
      .rx_data(rx_data), .status(status),
      .pulls(pulls), .tx_request(request), .tx_grant(tx_grant),
      .tx_data(wn_tx[7:0]), .tx_eop(is_tx && wn_tx[8]), .tx_err(1'b0),
      .rx_request(rx_req), .rx_grant(rx_grant),
      .rx_byte(rx_byte), .rx_eop(rx_eop), .rx_err(rx_err),
      .crc_in(crc_tail), .crc_ok(crc_ok),
      .crc_absorb(crc_absorb), .crc_bit(crc_bit), .crc_emit(crc_emit));

    // word and stop are combinational pulses: register them so every local
    // leaves the tile from a flop.
    reg [1:0] pulse_q;
    always @(posedge clk)
      if (!rst_n) pulse_q <= 2'b00;
      else        pulse_q <= {stop, word};
    assign serial_out = {active, out, pulse_q};
  end

  always @(posedge clk)
    if (!run || seen_clear) seen <= 4'd0;
    else                    seen <= seen | locals;
endmodule
`default_nettype wire

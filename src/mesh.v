`default_nettype none
// =============================================================================
// mesh: the chip's fabric of 15 processing elements (PEs).
//
// Cell map (3 rows x 5 columns, cell number = 5 * row + column):
//
//            col 0      col 1     col 2     col 3     col 4
//   row 0    0 shifter  1 logic   2 io      3 logic   4 timer
//   row 1    5 shifter  6 crc*    7 shifter 8 timer   9 io
//   row 2   10 timer   11 timer  12 logic  13 timer  14 timer
//
//   * cell 6 is also the word port: the PE beside the word network.
//
// Every PE has four 1-bit outputs ("locals") and up to eight 1-bit inputs
// ("sinks"). Routing uses eight overlapping 2 x 2 windows:
//
//   window g = 4 * row + col (row 0..1, col 0..3) covers the cells
//   5r+c, 5r+c+1, 5(r+1)+c and 5(r+1)+c+1.
//
//   - A sink selects any local of any window its cell belongs to, or a
//     window wire entering one of those windows.
//   - Each window drives four window wires, two to each of the windows two
//     columns over (col ^ 2) in rows 0 and 1. A wire carries one local of
//     its own window, never another wire, so a combinational path is at
//     most local -> window wire -> sink.
//
// Every local is a register (the shifter's word and stop pulses are
// registered here), so no configuration can close a combinational loop.
//
// Configuration vector (cfg), held by mesh_cfg:
//   cell c at [512c, 512c+512):
//     [  48, 192)  logic cells: LUT field, part 2 (see mesh_logic)
//     [ 192, 312)  sink selectors, sink_bits(c) bits each
//     [ 312, 368)  logic cells: LUT field, part 3
//     [ 368, 512)  the PE's own field ("tile"):
//                    io     {pad B [51:46], pad A [45:40], outputs [39:0]},
//                           a pad field {invert, push-pull, pad[2:0], used}
//                    timer  {phase, mode, period, first}, 16 bits each
//                    crc    word-port select [106], shifter link [103:102]
//                    logic  LUT field, part 1
//                  Shifter and CRC registers are written by the host over
//                  the parameter port instead.
//   word network at [7680, 7808): see the wnet instance below
//   window wire w at [7808 + 5w, +5): 0 none, v = 1..16 local v - 1 of the
//   source window (v - 1 = 4m + k: local k of the window's cell m)
//
// PE locals and sinks:
//   io       locals: 4 conditioned pin events (io_tile)
//            sinks:  0 pad A value, 1 pad A enable, 2 pad B value,
//                    3 pad B enable
//   timer    locals: tick, level, rise, fall (counter mode: level, tick)
//            sinks:  0 start, 1 stop, 2 aux
//   shifter  locals: word, stop, out, active
//            sinks:  0 start, 1 shift, 2 sample, 3 abort, 4 in, 5 end
//   crc      locals: ok, serial out (at the word port: the reader's data
//                    available, or out when bit 106 is set), compare-tap
//                    match, compare-tap mismatch
//            sinks:  0 init, 1 absorb, 2 emit, 3 data, 4 level,
//                    5 word-network gate (word port only)
//   logic    locals: LUT registers q0-q3, or the control actor's outputs
//            sinks:  inputs 0-7 (see mesh_logic)
//
// Host side:
//   host_ev    one-clock events, read by io outputs in host-event mode
//   seen       a sticky flag per local (4 per cell), cleared by seen_clear
//   param_*    a register write into a PE: shifter registers 1-6 and 7 (a
//              byte for a host-fed stream), CRC registers 0-7, the timer's
//              counter limit (register 0), the logic PE's host flags
//   rx_*       a one-byte receive register per shifter whose received
//              bytes do not go to the word network
// =============================================================================
module mesh (
  input  wire          clk,
  input  wire          rst_n,
  input  wire          run_req,
  input  wire [3:0]    host_ev,
  output wire [59:0]   seen,
  input  wire          seen_clear,
  input  wire          param_we,
  input  wire [3:0]    param_cell,
  input  wire [2:0]    param_addr,
  input  wire [15:0]   param_data,
  input  wire [7967:0] cfg,
  input  wire [7:0]    pins,            // pad levels
  output reg  [7:0]    pad_oe,
  output reg  [7:0]    pad_out,
  output wire          ready,           // PE registers loaded; run follows run_req
  // word network <-> SRAM streams
  input  wire [15:0]   rd_data,
  input  wire          rd_valid,
  output wire          rd_ready,
  output wire [15:0]   wr_data,
  output wire          wr_valid,
  input  wire          wr_ready,
  // shifter bytes for the host
  output wire [14:0]   host_valid,
  output wire [119:0]  host_byte,
  output wire [14:0]   held_full,       // a shifter's host-fed byte not taken yet
  input  wire [14:0]   rx_pop,
  output wire [14:0]   rx_full,
  output wire [14:0]   rx_over,
  output wire [119:0]  rx_hold
);
  localparam N = 15, COLS = 5;
  localparam IO = 0, TIMER = 1, SHIFTER = 2, CRC = 3, LOGIC = 4;
  localparam WORD_PORT = 6;

  localparam CELL_BITS = 512;
  localparam SINK_LSB  = 192;
  localparam TILE_LSB  = 368;
  localparam WNET_LSB  = N * CELL_BITS;       // 7680
  localparam WIRE_LSB  = WNET_LSB + 128;      // 7808

  function integer kind(input integer c);
    case (c)
      2, 9:                 kind = IO;
      4, 8, 10, 11, 13, 14: kind = TIMER;
      0, 5, 7:              kind = SHIFTER;
      6:                    kind = CRC;
      default:              kind = LOGIC;     // 1, 3, 12
    endcase
  endfunction

  // --------------------------------------------------------------- windows
  function integer win_cell(input integer g, input integer m);  // cell m of window g, ascending
    win_cell = 5 * (g / 4) + (g % 4) + (m % 2) + 5 * (m / 2);
  endfunction
  function in_win(input integer c, input integer g);
    integer m;
    begin
      in_win = 0;
      for (m = 0; m < 4; m = m + 1)
        if (win_cell(g, m) == c) in_win = 1;
    end
  endfunction

  // Cell c's sink sources in selector order (selector v picks entry v - 2;
  // 0 is constant 0 and 1 constant 1). For each window holding the cell, in
  // ascending order: the locals of its cells not listed yet, then the four
  // wires entering it (from the source window in row 0, then in row 1).
  // An entry is 4x + k for local k of cell x, 64 + w for wire w, or -1
  // past the end.
  function integer sink_entry(input integer c, input integer n);
    integer g, m, x, k, e, r, t, src, cnt;
    reg     listed;
    begin
      sink_entry = -1;
      cnt = 0;
      for (g = 0; g < 8; g = g + 1) if (in_win(c, g)) begin
        for (m = 0; m < 4; m = m + 1) begin
          x = win_cell(g, m);
          listed = 0;
          for (e = 0; e < g; e = e + 1)
            if (in_win(c, e) && in_win(x, e)) listed = 1;
          if (!listed)
            for (k = 0; k < 4; k = k + 1) begin
              if (cnt == n) sink_entry = 4 * x + k;
              cnt = cnt + 1;
            end
        end
        for (r = 0; r < 2; r = r + 1) begin
          src = 4 * r + ((g % 4) ^ 2);
          for (t = 0; t < 2; t = t + 1) begin
            if (cnt == n) sink_entry = 64 + 4 * src + 2 * (g / 4) + t;
            cnt = cnt + 1;
          end
        end
      end
    end
  endfunction
  function integer sink_count(input integer c);
    integer n;
    begin
      sink_count = 0;
      for (n = 0; n < 64; n = n + 1)
        if (sink_entry(c, n) >= 0) sink_count = n + 1;
    end
  endfunction
  // Selector width: 5 bits while the constants and entries fit in 32 values.
  function integer sink_bits(input integer c);
    sink_bits = 2 + sink_count(c) > 32 ? 6 : 5;
  endfunction
  function integer sinks_of(input integer c);
    sinks_of = kind(c) == LOGIC ? 8 : 6;
  endfunction

  // --------------------------------------------------------- load and run
  // The PEs take their settings over the first eight clocks after reset;
  // `ready` then rises and the fabric runs while run_req is high.
  reg [2:0] load;
  reg       loaded;
  always @(posedge clk)
    if (!rst_n) begin
      load   <= 3'd0;
      loaded <= 1'b0;
    end else if (!loaded) begin
      if (load == 3'd7) loaded <= 1'b1;
      load <= load + 3'd1;
    end
  assign ready = loaded;
  wire run = run_req && loaded;

  // ---------------------------------------------------------- shared nets
  wire [3:0]   local_out [0:N-1];
  wire [7:0]   sinks     [0:N-1];
  wire [7:0]   oe [0:N-1], ov [0:N-1];      // pad requests of the io cells
  wire [31:0]  window_wire;

  // Shifter FIFO handshakes and the CRC <-> shifter link.
  wire [7:0]   rx_byte [0:N-1];
  wire [N-1:0] rx_req, rx_grant, rx_eop, rx_err, tx_req, tx_grant;
  wire [N-1:0] crc_absorb, crc_bit, crc_emit;       // shifter -> CRC
  wire [N-1:0] crc_tail, crc_ok;                     // CRC -> shifter
  wire [1:0]   crc_link [0:N-1];                     // {east, linked}

  // Word network configuration and its shifter endpoints.
  wire [127:0] wc      = cfg[WNET_LSB +: 128];
  wire [3:0]   rx_cell = wc[112:109];                // shifter feeding the network (15: none)
  wire [3:0]   tx_cell = wc[116:113];                // shifter fed by the network (15: none)
  wire         tap_match, tap_mismatch, wn_rx_ready, wn_tx_valid;
  wire [15:0]  wn_tx;

  // ----------------------------------------------------------------- cells
  genvar c, n, k;
  generate for (c = 0; c < N; c = c + 1) begin: cells
    localparam COL = c % COLS;
    localparam EAST = COL < COLS-1 ? c + 1 : c;      // neighbours (itself at an edge)
    localparam WEST = COL > 0      ? c - 1 : c;
    wire [CELL_BITS-1:0] cc         = cfg[c*CELL_BITS +: CELL_BITS];
    wire [143:0]         tile_cfg   = cc[TILE_LSB +: 144];
    wire                 param_here = param_we && param_cell == c;
    wire [5:0]           s          = sinks[c][5:0];
    wire [3:0]           pe_out;                     // the PE's locals

    // A CRC's link to the shifter beside it: its register 6, bits [7:6].
    assign crc_link[c] = tile_cfg[16*6+6 +: 2];

    if (kind(c) == IO) begin: io_pe
      io_tile core(.clk(clk), .run(run), .pins(pins), .cfg(tile_cfg[39:0]),
                   .out(pe_out), .host_ev(host_ev));
      // Pad A from sinks 0/1, pad B from sinks 2/3. A pad is driven only
      // while the fabric runs; open drain releases it for a 1.
      wire [5:0] fa = tile_cfg[45:40], fb = tile_cfg[51:46];
      wire va = s[0] ^ fa[5], vb = s[2] ^ fb[5];
      wire ea = run && fa[0] && s[1] && (fa[4] || !va);
      wire eb = run && fb[0] && s[3] && (fb[4] || !vb);
      assign oe[c] = (ea ? 8'd1 << fa[3:1] : 8'd0) | (eb ? 8'd1 << fb[3:1] : 8'd0);
      assign ov[c] = (ea && fa[4] && va ? 8'd1 << fa[3:1] : 8'd0)
                   | (eb && fb[4] && vb ? 8'd1 << fb[3:1] : 8'd0);
    end else begin: no_pads
      assign oe[c] = 8'd0;
      assign ov[c] = 8'd0;
    end

    if (kind(c) == TIMER) begin: timer_pe
      wire tick, running, configured, level, rise, fall;
      wire [15:0] captured;
      // A host write of register 0 sets the limit in counter mode.
      wire live_we = loaded && param_here && param_addr == 3'd0;
      grid_timer #(.LIVE(0)) core(
        .clk(clk), .rst_n(rst_n), .arm(run), .cfg_we(!loaded),
        .cfg_first(tile_cfg[15:0]), .cfg_period(tile_cfg[31:16]),
        .live_we(live_we), .live_first(param_data), .live_period(16'd1),
        .mode(tile_cfg[47:32]), .phase(tile_cfg[63:48]),
        .start(s[0]), .stop(s[1]), .aux(s[2]),
        .tick(tick), .running(running), .configured(configured),
        .level(level), .rise(rise), .fall(fall), .captured(captured));
      // mode bit 2 selects counter mode: locals {reached, at least}.
      assign pe_out = tile_cfg[34] ? {2'b0, tick, level} : {fall, rise, level, tick};
    end

    if (kind(c) == SHIFTER) begin: shifter_pe
      // Fabric lines: 1 start, 2 shift, 3 abort, 4 sample; levels 33 in,
      // 34 burst end.
      wire [63:0] lines = {29'b0, s[5], s[4], 1'b0, 27'b0, s[2], s[3], s[1], s[0], 1'b0};
      // The linked CRC: the one east with link 01, or the one west with 11.
      wire east_link = EAST != c && kind(EAST) == CRC && crc_link[EAST] == 2'b01;
      wire west_link = WEST != c && kind(WEST) == CRC && crc_link[WEST] == 2'b11;
      wire tail_in   = east_link ? crc_tail[EAST] : west_link ? crc_tail[WEST] : 1'b0;
      wire ok_in     = east_link ? crc_ok[EAST]   : west_link ? crc_ok[WEST]   : 1'b1;

      // Register 7: a byte the host loads for a host-fed stream. The shifter
      // takes it at its next byte request; held_full shows it pending.
      reg [7:0] held;
      reg       full;
      always @(posedge clk)
        if (!rst_n || !run) full <= 1'b0;
        else if (loaded && param_here && param_addr == 3'd7) begin
          held <= param_data[7:0];
          full <= 1'b1;
        end else if (tx_cell != c && tx_req[c] && full) full <= 1'b0;
      assign held_full[c] = full;
      // The grant is the TX source's readiness: the word network's valid,
      // or the held byte. The shifter reads it only while it requests, so
      // the request never loops back into its own start decision.
      assign tx_grant[c] = tx_cell == c ? wn_tx_valid : full;

      wire word, stop, out, active, pulls;
      wire [15:0] rx_data, status;
      fabric_shifter core(
        .clk(clk), .rst_n(rst_n), .enable(run),
        .cfg_we(loaded && param_here), .cfg_addr(param_addr), .cfg_data(param_data),
        .cfg_bank(2'b11), .ctx_next(1'b0), .lines(lines), .pulls(pulls),
        .tx_request(tx_req[c]), .tx_grant(tx_grant[c]),
        .tx_data(tx_cell == c ? wn_tx[7:0] : held), .tx_eop(tx_cell == c && wn_tx[8]),
        .tx_err(1'b0),
        .rx_request(rx_req[c]), .rx_grant(rx_grant[c]),
        .crc_in(tail_in), .crc_ok(ok_in),
        .rx_byte(rx_byte[c]), .rx_eop(rx_eop[c]), .rx_err(rx_err[c]),
        .out(out), .active(active), .word_pulse(word), .stop_pulse(stop),
        .rx_data(rx_data), .status(status),
        .crc_absorb(crc_absorb[c]), .crc_bit(crc_bit[c]), .crc_emit(crc_emit[c]));

      // word and stop are combinational pulses: register them so every
      // local leaves its PE from a flop.
      reg [1:0] pulse_q;
      always @(posedge clk)
        if (!rst_n) pulse_q <= 2'b00;
        else        pulse_q <= {stop, word};
      assign pe_out = {active, out, pulse_q};

      // Received bytes go to the word network if this is its rx cell, else
      // to the host's one-byte receive register.
      assign rx_grant[c]   = rx_cell == c ? rx_req[c] && wn_rx_ready : rx_req[c];
      assign host_valid[c] = rx_cell != c && rx_req[c];
      reg [7:0] rx_q;
      reg       rx_f, rx_o;
      always @(posedge clk)
        if (!run) begin
          rx_f <= 1'b0;
          rx_o <= 1'b0;
        end else if (host_valid[c] && (!rx_f || rx_pop[c])) begin
          rx_q <= rx_byte[c];
          rx_f <= 1'b1;
        end else begin
          if (host_valid[c]) rx_o <= 1'b1;            // a byte arrived while full
          if (rx_pop[c])     rx_f <= 1'b0;
        end
      assign rx_full[c]      = rx_f;
      assign rx_over[c]      = rx_o;
      assign rx_hold[8*c+:8] = rx_q;
    end else begin: no_shifter
      assign rx_req[c]       = 1'b0;
      assign rx_byte[c]      = 8'd0;
      assign rx_eop[c]       = 1'b0;
      assign rx_err[c]       = 1'b0;
      assign rx_grant[c]     = 1'b0;
      assign tx_req[c]       = 1'b0;
      assign tx_grant[c]     = 1'b0;
      assign crc_absorb[c]   = 1'b0;
      assign crc_bit[c]      = 1'b0;
      assign crc_emit[c]     = 1'b0;
      assign held_full[c]    = 1'b0;
      assign host_valid[c]   = 1'b0;
      assign rx_full[c]      = 1'b0;
      assign rx_over[c]      = 1'b0;
      assign rx_hold[8*c+:8] = 8'd0;
    end
    assign host_byte[8*c+:8] = rx_byte[c];

    if (kind(c) == CRC) begin: crc_pe
      // Fabric lines: 1 init, 2 absorb, 3 emit; levels 33 data, 34 level.
      wire [63:0] lines = {29'b0, s[4], s[3], 1'b0, 28'b0, s[2], s[1], s[0], 1'b0};
      // Link inputs from the shifters beside it, {east, west}.
      localparam HAS_E = EAST != c && kind(EAST) == SHIFTER;
      localparam HAS_W = WEST != c && kind(WEST) == SHIFTER;
      wire [1:0] link_absorb = {HAS_E ? crc_absorb[EAST] : 1'b0, HAS_W ? crc_absorb[WEST] : 1'b0};
      wire [1:0] link_bit    = {HAS_E ? crc_bit[EAST]    : 1'b0, HAS_W ? crc_bit[WEST]    : 1'b0};
      wire [1:0] link_emit   = {HAS_E ? crc_emit[EAST]   : 1'b0, HAS_W ? crc_emit[WEST]   : 1'b0};
      wire ok, out, tail;
      wire [31:0] value;
      fabric_crc core(
        .clk(clk), .rst_n(rst_n), .enable(run),
        .cfg_we(loaded && param_here), .cfg_addr(param_addr), .cfg_data(param_data),
        .lines(lines), .link_absorb(link_absorb), .link_bit(link_bit), .link_emit(link_emit),
        .out(out), .tail_out(tail), .ok(ok), .value(value));
      assign crc_tail[c] = tail;
      assign crc_ok[c]   = ok;
      if (c == WORD_PORT) begin: word_port
        assign pe_out = {tap_mismatch, tap_match, tile_cfg[16*6+10] ? out : rd_valid, ok};
      end else begin: plain
        assign pe_out = {2'b0, out, ok};
      end
    end else begin: no_crc
      assign crc_tail[c] = 1'b0;
      assign crc_ok[c]   = 1'b0;
    end

    if (kind(c) == LOGIC) begin: logic_pe
      mesh_logic core(
        .clk(clk), .rst_n(rst_n), .run(run),
        .cfg({cc[312 +: 56], cc[48 +: 144], tile_cfg}),
        .in(sinks[c]), .hw(param_here), .hdata(param_data[3:0]), .hmask(param_data[7:4]),
        .loc(pe_out));
    end

    assign local_out[c] = pe_out;

    // Sinks: selector v picks 0, 1 or entry v - 2 of the cell's list.
    localparam SB = sink_bits(c), L = sink_count(c);
    wire [63:0] source;
    assign source[1:0] = 2'b10;
    for (n = 0; n < 62; n = n + 1) begin: src
      localparam integer ENTRY = sink_entry(c, n);
      if (ENTRY >= 64)     begin: w assign source[2+n] = window_wire[ENTRY-64]; end
      else if (ENTRY >= 0) begin: l assign source[2+n] = local_out[ENTRY/4][ENTRY%4]; end
      else                 begin: z assign source[2+n] = 1'b0; end
    end
    for (k = 0; k < 8; k = k + 1) begin: sink
      if (k < sinks_of(c)) begin: used
        wire [SB-1:0] v  = cc[SINK_LSB + SB*k +: SB];
        wire [5:0]    vi = {{(6-SB){1'b0}}, v};
        assign sinks[c][k] = vi < 6'(2 + L) ? source[vi] : 1'b0;
      end else begin: unused
        assign sinks[c][k] = 1'b0;
      end
    end

    // Sticky flags for the host's waits.
    reg [3:0] seen_q;
    always @(posedge clk)
      if (!run || seen_clear) seen_q <= 4'd0;
      else                    seen_q <= seen_q | local_out[c];
    assign seen[4*c+:4] = seen_q;
  end endgenerate

  // ---------------------------------------------------------- window wires
  // Wire w = 4h + 2r + t leaves window h for the window two columns over in
  // row r. Selector v picks local v - 1 of window h (0: none).
  genvar h, m;
  generate for (h = 0; h < 8; h = h + 1) begin: window
    wire [15:0] locals;
    for (m = 0; m < 4; m = m + 1) begin: member
      assign locals[4*m +: 4] = local_out[win_cell(h, m)];
    end
    for (k = 0; k < 4; k = k + 1) begin: wire_out
      wire [4:0] v = cfg[WIRE_LSB + 5*(4*h+k) +: 5];
      wire [3:0] i = v[3:0] - 4'd1;                  // v in 1..16 -> local 0..15
      assign window_wire[4*h+k] = v != 5'd0 && v <= 5'd16 ? locals[i] : 1'b0;
    end
  end endgenerate

  // ------------------------------------------------------------------ pads
  integer p;
  always @* begin
    pad_oe  = 8'd0;
    pad_out = 8'd0;
    for (p = 0; p < N; p = p + 1) begin
      pad_oe  = pad_oe  | oe[p];
      pad_out = pad_out | ov[p];
    end
  end

  // ---------------------------------------------------------- word network
  // wc: sink selects [31:0]; escape match0, match1, byte, repl0, repl1
  // [71:32]; compare value [87:72] and mask [103:88]; split msb-first [104];
  // compare-tap source [108:105]; rx cell [112:109]; tx cell [116:113].
  wire       rx_on   = rx_cell < N;
  wire [3:0] rx_from = rx_on ? rx_cell : 4'd0;
  wire       tx_on   = tx_cell < N;
  wire [3:0] tx_to   = tx_on ? tx_cell : 4'd0;
  wire [1:0] rx_tag  = rx_on ? {rx_err[rx_from], rx_eop[rx_from]} : 2'b00;
  wire       cmp_match, st_ready, cap_ready, valid_config;
  wnet words(
    .clk(clk), .rst_n(rst_n), .sel(wc[31:0]),
    .esc_match0(wc[39:32]), .esc_match1(wc[47:40]), .esc_byte(wc[55:48]),
    .esc_repl0(wc[63:56]), .esc_repl1(wc[71:64]),
    .cmp_value(wc[87:72]), .cmp_mask(wc[103:88]),
    .gate_open(sinks[WORD_PORT][5]), .cmp_match(cmp_match),
    .split_msb_first(wc[104]), .tap_sel(wc[108:105]),
    .tap_match(tap_match), .tap_mismatch(tap_mismatch),
    .rd_data(rd_data), .rd_valid(rd_valid), .rd_ready(rd_ready),
    .rx_data({6'd0, rx_tag, rx_byte[rx_from]}), .rx_valid(rx_on && rx_req[rx_from]),
    .rx_ready(wn_rx_ready),
    .st_data(16'd0), .st_valid(1'b0), .st_ready(st_ready),
    .cap_data(16'd0), .cap_valid(1'b0), .cap_ready(cap_ready),
    .wr_data(wr_data), .wr_valid(wr_valid), .wr_ready(wr_ready),
    .tx_data(wn_tx), .tx_valid(wn_tx_valid), .tx_ready(tx_on && tx_req[tx_to]),
    .valid_config(valid_config));
endmodule


// =============================================================================
// mesh_logic: the logic PE.
//
// Eight 4-input LUTs, each with an output register q[k], and four host flags
// h[3:0]. The locals are q[3:0], or the control actor's outputs.
//
// cfg (344 bits):
//   LUT k at [40k +: 40]: truth table [15:0] (indexed {in3, in2, in1, in0}),
//     input i select [16+5i +: 5] from the pool, enable [38:36] (0 every
//     clock, 1-6 sink 0-5, 7 never), start value [39]
//   pool: 0-5 sink 0-5, 6-13 q0-q7, 14-17 h0-h3, 18 zero, 19 one
//   [343] control-actor mode
//   Actor: a four-state machine. State s has two rows at [12s +: 12], row r
//     at [12s+6r +: 6] = {next[5:4], event[3:0]} (event 0 none, 1-8 input
//     0-7): it moves to row 0's next if row 0's event is high, else to row
//     1's if that one is, else stays; state 0 while stopped. Output j in
//     state s selects [48+16s+4j +: 4] (0 zero, 1 one, 2-9 input 0-7) and
//     is registered: an actor's output follows its inputs a clock later.
// Host flags: a parameter write while running sets the flags selected by
// data[7:4] to data[3:0]; all are cleared while stopped.
// =============================================================================
module mesh_logic (
  input  wire         clk,
  input  wire         rst_n,
  input  wire         run,
  input  wire [343:0] cfg,
  input  wire [7:0]   in,
  input  wire         hw,
  input  wire [3:0]   hdata,
  input  wire [3:0]   hmask,
  output wire [3:0]   loc
);
  reg [7:0] q;
  reg [3:0] h;
  always @(posedge clk)
    if (!rst_n || !run) h <= 4'd0;
    else if (hw)        h <= (h & ~hmask) | (hdata & hmask);

  wire [31:0] pool    = {12'b0, 1'b1, 1'b0, h, q, in[5:0]};
  wire [7:0]  enables = {1'b0, in[5:0], 1'b1};

  genvar k;
  generate for (k = 0; k < 8; k = k + 1) begin: lut
    wire [39:0] f     = cfg[40*k +: 40];
    wire [15:0] truth = f[15:0];
    wire [3:0]  idx   = {pool[f[35:31]], pool[f[30:26]], pool[f[25:21]], pool[f[20:16]]};
    always @(posedge clk)
      if (!rst_n || !run)         q[k] <= f[39];
      else if (enables[f[38:36]]) q[k] <= truth[idx];
  end endgenerate

  // Control actor.
  reg  [1:0]  state;
  wire [11:0] rows   = cfg[12*state +: 12];
  wire [9:0]  pick   = {in, 1'b1, 1'b0};     // 0 zero, 1 one, 2-9 input 0-7
  wire [8:0]  events = {in, 1'b0};           // 0 none, 1-8 input 0-7
  wire hit0 = rows[3:0] < 4'd9 && events[rows[3:0]];
  wire hit1 = rows[9:6] < 4'd9 && events[rows[9:6]];
  always @(posedge clk)
    if (!rst_n || !run || !cfg[343]) state <= 2'd0;
    else if (hit0)                   state <= rows[5:4];
    else if (hit1)                   state <= rows[11:10];

  wire [15:0] selects = cfg[48 + 16*state +: 16];
  reg  [3:0]  actor_out;
  integer j;
  always @(posedge clk)
    for (j = 0; j < 4; j = j + 1)
      actor_out[j] <= rst_n && selects[4*j +: 4] < 4'd10 && pick[selects[4*j +: 4]];

  assign loc = cfg[343] ? actor_out : q[3:0];
endmodule
`default_nettype wire

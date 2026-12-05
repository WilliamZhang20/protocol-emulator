`default_nettype none
// =============================================================================
// mesh: the chip's fabric of 15 processing elements (PEs).
//
// Cell map (3 rows x 5 columns, cell number = 5 * row + column):
//
//            col 0      col 1     col 2     col 3     col 4
//   row 0    0 logic    1 logic   2 logic   3 timer   4 timer
//   row 1    5 timer   6 crc*    7 shifter 8 io      9 shifter
//   row 2   10 shifter 11 io     12 timer  13 shifter 14 timer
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
// Configuration vector, written a byte at a time through config_store:
//   cell c at [512c, 512c+512), held in the cell's tile (cell_config):
//     [  48, 192)  logic cells: LUT field, part 2 (see logic_pe)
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
//   held by config_store and passed in as cfg_top:
//   word network at [9216, 9344): see the word_network instance below
//   window wire w at [9344 + 5w, +5): 0 none, v = 1..16 local v - 1 of the
//   source window (v - 1 = 4m + k: local k of the window's cell m)
//
// PE locals and sinks:
//   io       locals: 4 conditioned pin events (io_pe)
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
//            sinks:  inputs 0-7 (see logic_pe)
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
  output wire [71:0]   seen,
  input  wire          seen_clear,
  input  wire          param_we,
  input  wire [4:0]    param_cell,
  input  wire [2:0]    param_addr,
  input  wire [15:0]   param_data,
  // configuration: the staged byte write (config_store) for the tiles'
  // own bits, and the word-network and window-wire bits held by the store
  input  wire          cfg_strobe,
  input  wire [10:0]   cfg_addr,
  input  wire [7:0]    cfg_data,
  input  wire          cfg_rn,
  input  wire [367:0]  cfg_top,         // vector bits [9216, 9584)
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
  output wire [17:0]   host_valid,
  output wire [143:0]  host_byte,
  output wire [17:0]   held_full,       // a shifter's host-fed byte not taken yet
  input  wire [17:0]   rx_pop,
  output wire [17:0]   rx_full,
  output wire [17:0]   rx_over,
  output wire [143:0]  rx_hold
);
  localparam N = 18, COLS = 6;
  localparam IO = 0, TIMER = 1, SHIFTER = 2, CRC = 3, LOGIC = 4;

  function integer kind(input integer c);
    case (c)
      5, 11, 12:           kind = IO;
      1, 2, 3, 4, 6, 9, 16: kind = TIMER;
      8, 10, 13, 14:       kind = SHIFTER;
      7:                   kind = CRC;
      default:             kind = LOGIC; // 0, 15, 17
    endcase
  endfunction

  // The compiler's OverlapGeometry generates exact source-list tables for
  // the 10 overlapping 2x2 windows and 48 directed-track wires.
  function integer sink_count(input integer c);
    case (c)
      0, 5, 12, 17: sink_count = 20;
      1, 4, 6, 11, 13, 16: sink_count = 32;
      2, 3, 14, 15: sink_count = 36;
      7, 10: sink_count = 52;
      8, 9: sink_count = 60;
      default: sink_count = 0;
    endcase
  endfunction
  function integer sink_bits(input integer c);
    sink_bits = 2 + sink_count(c) > 32 ? 6 : 5;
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
  wire [7:0]   oe [0:N-1], ov [0:N-1];      // pad requests of the io cells
  wire [47:0]  window_wire;
  wire [71:0]  local_flat;
  wire [1079:0] source_flat;
  genvar lf;
  generate for (lf = 0; lf < N; lf = lf + 1) begin: flatten_locals
    assign local_flat[4*lf +: 4] = local_out[lf];
  end endgenerate
  mesh_3x6_interconnect routing(
    .local_flat(local_flat), .cfg_top(cfg_top),
    .window_wire(window_wire), .source_flat(source_flat));
  wire         gate_open;                    // the word port's gate sink

  // Shifter FIFO handshakes and the CRC <-> shifter link.
  wire [7:0]   rx_byte [0:N-1];
  wire [N-1:0] rx_req, rx_eop, rx_err, tx_req;
  wire [N-1:0] crc_absorb, crc_bit, crc_emit;       // shifter -> CRC
  wire [N-1:0] crc_tail, crc_ok;                     // CRC -> shifter
  wire [1:0]   crc_link [0:N-1];                     // {east, linked}

  // Word network configuration and its shifter endpoints.
  wire [127:0] wc      = cfg_top[127:0];
  wire [3:0]   rx_cell = wc[112:109];                // shifter feeding the network (15: none)
  wire [3:0]   tx_cell = wc[116:113];                // shifter fed by the network (15: none)
  wire         tap_match, tap_mismatch, wn_rx_ready, wn_tx_valid;
  wire [6:0]   cmp_capture_sel = wc[123:117]; // cell*4 + local, 127 disables
  wire         cmp_capture;
  wire [15:0]  wn_tx;

  // ----------------------------------------------------------------- cells
  // Each cell is one tile (tile_*.v): its configuration, sink selectors, PE
  // and flags. Everything that depends on the cell number is decoded here
  // and passed in as a select, so all tiles of a kind are the same block.
  genvar c, n;
  generate for (c = 0; c < N; c = c + 1) begin: cells
    localparam COL  = c % COLS;
    localparam EAST = COL < COLS-1 ? c + 1 : c;      // neighbours (itself at an edge)
    localparam WEST = COL > 0      ? c - 1 : c;
    localparam [0:0] NARROW = sink_bits(c) == 5;
    localparam [4:0] C5 = c;

    wire cfg_sel    = cfg_addr[10:6] == C5;
    wire param_here = param_we && param_cell == C5;

    // The cell's source list: entry n is a local of a cell in one of its
    // windows or a window wire entering one of them (sink_items).
    wire [59:0] source = source_flat[60*c +: 60];

    if (kind(c) == IO) begin: io
      tile_io tile(
        .clk(clk), .run(run),
        .cfg_strobe(cfg_strobe), .cfg_sel(cfg_sel), .cfg_byte(cfg_addr[5:0]),
        .cfg_data(cfg_data), .cfg_rn(cfg_rn),
        .source(source), .narrow(NARROW), .locals(local_out[c]),
        .seen_clear(seen_clear), .seen(seen[4*c +: 4]),
        .pins(pins), .host_ev(host_ev), .pad_oe(oe[c]), .pad_out(ov[c]));
    end else begin: no_pads
      assign oe[c] = 8'd0;
      assign ov[c] = 8'd0;
    end

    if (kind(c) == TIMER) begin: timer
      tile_timer tile(
        .clk(clk), .rst_n(rst_n), .run(run), .loaded(loaded),
        .cfg_strobe(cfg_strobe), .cfg_sel(cfg_sel), .cfg_byte(cfg_addr[5:0]),
        .cfg_data(cfg_data), .cfg_rn(cfg_rn),
        .param_here(param_here), .param_addr(param_addr), .param_data(param_data),
        .source(source), .narrow(NARROW), .locals(local_out[c]),
        .seen_clear(seen_clear), .seen(seen[4*c +: 4]));
    end

    if (kind(c) == LOGIC) begin: logic_
      tile_logic tile(
        .clk(clk), .rst_n(rst_n), .run(run),
        .cfg_strobe(cfg_strobe), .cfg_sel(cfg_sel), .cfg_byte(cfg_addr[5:0]),
        .cfg_data(cfg_data), .cfg_rn(cfg_rn),
        .param_here(param_here), .param_data(param_data),
        .source(source), .narrow(NARROW), .locals(local_out[c]),
        .seen_clear(seen_clear), .seen(seen[4*c +: 4]));
    end

    if (kind(c) == SHIFTER) begin: shifter
      // The linked CRC: the one east with link 01, or the one west with 11.
      localparam CRC_E = EAST != c && kind(EAST) == CRC;
      localparam CRC_W = WEST != c && kind(WEST) == CRC;
      wire east_link = CRC_E && crc_link[EAST] == 2'b01;
      wire west_link = CRC_W && crc_link[WEST] == 2'b11;
      wire tail_in   = east_link ? crc_tail[EAST] : west_link ? crc_tail[WEST] : 1'b0;
      wire ok_in     = east_link ? crc_ok[EAST]   : west_link ? crc_ok[WEST]   : 1'b1;
      tile_shifter tile(
        .clk(clk), .rst_n(rst_n), .run(run), .loaded(loaded),
        .cfg_strobe(cfg_strobe), .cfg_sel(cfg_sel), .cfg_byte(cfg_addr[5:0]),
        .cfg_data(cfg_data), .cfg_rn(cfg_rn),
        .param_here(param_here), .param_addr(param_addr), .param_data(param_data),
        .source(source), .narrow(NARROW), .locals(local_out[c]),
        .seen_clear(seen_clear), .seen(seen[4*c +: 4]),
        .is_tx(tx_cell == C5[3:0]), .is_rx(rx_cell == C5[3:0]),
        .wn_tx_valid(wn_tx_valid), .wn_tx(wn_tx[8:0]), .wn_rx_ready(wn_rx_ready),
        .tx_req(tx_req[c]), .rx_req(rx_req[c]),
        .rx_byte(rx_byte[c]), .rx_eop(rx_eop[c]), .rx_err(rx_err[c]),
        .held_full(held_full[c]), .host_valid(host_valid[c]), .rx_pop(rx_pop[c]),
        .rx_full(rx_full[c]), .rx_over(rx_over[c]), .rx_hold(rx_hold[8*c +: 8]),
        .crc_tail(tail_in), .crc_ok(ok_in),
        .crc_absorb(crc_absorb[c]), .crc_bit(crc_bit[c]), .crc_emit(crc_emit[c]));
    end else begin: no_shifter
      assign rx_req[c]       = 1'b0;
      assign rx_byte[c]      = 8'd0;
      assign rx_eop[c]       = 1'b0;
      assign rx_err[c]       = 1'b0;
      assign tx_req[c]       = 1'b0;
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

    if (kind(c) == CRC) begin: crc
      // Link inputs from the shifters beside it, {east, west}.
      localparam HAS_E = EAST != c && kind(EAST) == SHIFTER;
      localparam HAS_W = WEST != c && kind(WEST) == SHIFTER;
      tile_crc tile(
        .clk(clk), .rst_n(rst_n), .run(run), .loaded(loaded),
        .cfg_strobe(cfg_strobe), .cfg_sel(cfg_sel), .cfg_byte(cfg_addr[5:0]),
        .cfg_data(cfg_data), .cfg_rn(cfg_rn),
        .param_here(param_here), .param_addr(param_addr), .param_data(param_data),
        .source(source), .narrow(NARROW), .locals(local_out[c]),
        .seen_clear(seen_clear), .seen(seen[4*c +: 4]),
        .rd_valid(rd_valid), .tap_match(tap_match), .tap_mismatch(tap_mismatch),
        .gate_open(gate_open),
        .link_absorb({HAS_E ? crc_absorb[EAST] : 1'b0, HAS_W ? crc_absorb[WEST] : 1'b0}),
        .link_bit   ({HAS_E ? crc_bit[EAST]    : 1'b0, HAS_W ? crc_bit[WEST]    : 1'b0}),
        .link_emit  ({HAS_E ? crc_emit[EAST]   : 1'b0, HAS_W ? crc_emit[WEST]   : 1'b0}),
        .crc_link(crc_link[c]), .crc_tail(crc_tail[c]), .crc_ok(crc_ok[c]));
    end else begin: no_crc
      assign crc_link[c] = 2'b00;
      assign crc_tail[c] = 1'b0;
      assign crc_ok[c]   = 1'b0;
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
  wire       rx_on   = rx_cell != 4'd15;
  wire [4:0] rx_from = rx_on ? {1'b0, rx_cell} : 5'd0;
  wire       tx_on   = tx_cell != 4'd15;
  wire [4:0] tx_to   = tx_on ? {1'b0, tx_cell} : 5'd0;
  wire [1:0] rx_tag  = rx_on ? {rx_err[rx_from], rx_eop[rx_from]} : 2'b00;
  genvar cc;
  wire [N-1:0] cmp_capture_cell;
  generate for (cc = 0; cc < N; cc = cc + 1) begin: capture_decode
    assign cmp_capture_cell[cc] = (cmp_capture_sel[6:2] == cc) &&
                                     local_out[cc][cmp_capture_sel[1:0]];
  end endgenerate
  assign cmp_capture = |cmp_capture_cell;
  wire       cmp_match, st_ready, cap_ready, valid_config;
  word_network words(
    .clk(clk), .rst_n(rst_n), .sel(wc[31:0]),
    .esc_match0(wc[39:32]), .esc_match1(wc[47:40]), .esc_byte(wc[55:48]),
    .esc_repl0(wc[63:56]), .esc_repl1(wc[71:64]),
    .cmp_value(wc[87:72]), .cmp_mask(wc[103:88]),
    .cmp_dynamic(wc[126]),
    .cmp_capture(cmp_capture),
    .gate_open(gate_open), .cmp_match(cmp_match),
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

`default_nettype wire

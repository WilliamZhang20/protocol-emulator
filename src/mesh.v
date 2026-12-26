`default_nettype none
// exp/switch-grid: the switch grid is this branch's fabric; define
// WINDOW_FABRIC for the window fabric (exp/edge-io-c) instead.
`ifndef WINDOW_FABRIC
`define SWITCH_GRID
`endif
// =============================================================================
// mesh: the chip's fabric of 15 processing elements (PEs).
//
// Logical cell IDs. GRID15 maps these to physical positions with owner()
// and uses a separate routing image. See docs/GRID15.md.
//
//            col 0      col 1     col 2     col 3     col 4
//   row 0    0 logic    1 logic   2 logic   3 timer   4 timer
//   row 1    5 timer   6 shift*  7 shifter 8 timer+  9 shifter
//   row 2   10 shifter 11 timer+ 12 timer  13 shifter 14 timer
//
//   * GRID15 has a fifth shifter at 6. Legacy window/switch builds have a CRC there.
//   + cells 8 and 11 are timers (edge-io revision D; empty in A and C):
//     their io functions are io units of edge_io.v, at the edge beside the pins. Revision C
//     has three units (the third for the split pads 4-7, project.v). Each
//     unit's four pin events are appended to the cells' source lists
//     (items E0-E2; E2 only where it keeps the selector width: not in the
//     corner cells or cells 6-8); its pad sinks select any grid local.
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
//                    timer  {phase, mode, period, first}, 16 bits each
//                    crc    shifter link [103:102], word port owns alias bit [106]
//                    logic  LUT field, part 1
//                  Shifter and CRC registers are written by the host over
//                  the parameter port instead.
//   held by config_store and passed in as cfg_top:
//   word network at [7680, 7808): see the word_network instance below
//   window wire w at [7808 + 5w, +5): 0 none, v = 1..16 local v - 1 of the
//   source window (v - 1 = 4m + k: local k of the window's cell m)
//   edge io unit u at [7968 + 80u, +80), u = 0-2: see edge_io.v
//
// PE locals and sinks:
//   edge io locals: 4 conditioned pin events (io_pe), in every source list
//            sinks:  0 pad A value, 1 pad A enable, 2 pad B value,
//                    3 pad B enable (edge_io.v)
//   timer    locals: tick, level, rise, fall (counter mode: level, tick)
//            sinks:  0 start, 1 stop, 2 aux
//   shifter  locals: word, stop, out, active
//            sinks:  0 start, 1 shift, 2 sample, 3 abort, 4 in, 5 end
//   crc      locals: ok, serial out
//            sinks:  0 init, 1 absorb, 2 emit, 3 data, 4 level
//   word     events: available, match, mismatch. Also available as slot 6
//            aliases 1..3 (bit 106 selects serial out for alias 1).
//            gate:   slot 6 selector 5, owned by the word endpoint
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
  output wire page_mode,
  input  wire page_armed,
  output wire [8:0] page_offset, output wire [17:0] page_counts,
  input  wire          clk,
  input  wire          rst_n,
  input  wire          run_req,
  input  wire [3:0]    host_ev,
  output wire [71:0]   seen,            // 4 per cell, then 4 per edge io unit
  input  wire          seen_clear,
  input  wire          param_we,
  input  wire [3:0]    param_cell,
  input  wire [2:0]    param_addr,
  input  wire [15:0]   param_data,
  // configuration: the staged byte write (config_store) for the tiles'
  // own bits, and the word-network and window-wire bits held by the store
  input  wire          cfg_strobe,
  input  wire [10:0]   cfg_addr,
  input  wire [7:0]    cfg_data,
  input  wire          cfg_rn,
  input  wire [527:0]  cfg_top,         // vector bits [7680, 8208); the switch grid's
                                        // selectors (bytes [1026, 1106)) are held at the switches
  input  wire [7:0]    pins,            // pad levels
  output reg  [7:0]    pad_oe,
  output reg  [7:0]    pad_out,
  output wire          ready,           // PE registers loaded; run follows run_req
  // word network <-> SRAM streams
  input  wire [15:0]   rd_data,
  input  wire          rd_valid,
  output wire          rd_ready,
  output wire          replay_enable, replay_retry, replay_commit,
  output wire [15:0]   wr_data,
  output wire          wr_valid,
  input  wire          wr_ready,
  input  wire [8:0]    rd2_data,
  input  wire          rd2_valid,
  output wire          rd2_ready,
  output wire [7:0]    wr2_data,
  output wire          wr2_valid,
  input  wire          wr2_ready,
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
  localparam IO = 0, TIMER = 1, SHIFTER = 2, CRC = 3, LOGIC = 4, NONE = 5;
  localparam EDGE = 3;                        // io units at the edge (edge_io.v)

`ifdef GRID15
  localparam SLOT6_KIND = SHIFTER;
`else
  localparam SLOT6_KIND = CRC;
`endif
  function integer kind(input integer c);
    case (c)
      3, 4, 5, 8, 11, 12, 14: kind = TIMER;  // 8, 11: revision D (io in edge_io)
      7, 9, 10, 13:         kind = SHIFTER;
      6:                    kind = SLOT6_KIND;
      default:              kind = LOGIC;     // 0, 1, 2
    endcase
  endfunction

  // --------------------------------------------------------------- windows
  function integer win_cell(input integer g, input integer m);  // cell m of window g, ascending
    win_cell = 5 * (g / 4) + (g % 4) + (m % 2) + 5 * (m / 2);
  endfunction

  // Sink lists. A sink selector v picks constant 0 (v = 0), constant 1
  // (v = 1) or entry v - 2 of its cell's list. The list is a sequence of
  // items, four entries each: Cx is the four locals of cell x, Wg the four
  // window wires entering window g (from the source window in row 0, then
  // in row 1; wire t of each). For each window holding the cell, in
  // ascending order, the list names the cells not listed yet, then the
  // window's incoming wires. Every list ends with E0, E1 and, where it
  // keeps the cell's selector width (no corner cell's 5-bit selectors
  // widened, no list past 60 entries), E2: the four events of each edge io
  // unit (edge_io.v), after the window entries so the window entries keep
  // their selector values. E2 is in cells 1-3, 5, 9 and 11-13.
  localparam [4:0] C0 = 0,  C1 = 1,  C2 = 2,  C3 = 3,  C4 = 4,
                   C5 = 5,  C6 = 6,  C7 = 7,  C8 = 8,  C9 = 9,
                   C10 = 10, C11 = 11, C12 = 12, C13 = 13, C14 = 14,
                   W0 = 16, W1 = 17, W2 = 18, W3 = 19, W4 = 20, W5 = 21, W6 = 22, W7 = 23,
                   E0 = 24, E1 = 25, E2 = 26;
  localparam [19:0] END4 = {4{5'd31}};
  localparam [39:0] END8 = {8{5'd31}};
  function [74:0] sink_items(input integer c);     // 15 items, the first in the top bits
    case (c)
      0:  sink_items = {C0, C1, C5, C6, W0, E0, E1, END8};
      1:  sink_items = {C0, C1, C5, C6, W0, C2, C7, W1, E0, E1, E2, END4};
      2:  sink_items = {C1, C2, C6, C7, W1, C3, C8, W2, E0, E1, E2, END4};
      3:  sink_items = {C2, C3, C7, C8, W2, C4, C9, W3, E0, E1, E2, END4};
      4:  sink_items = {C3, C4, C8, C9, W3, E0, E1, END8};
      5:  sink_items = {C0, C1, C5, C6, W0, C10, C11, W4, E0, E1, E2, END4};
      6:  sink_items = {C0, C1, C5, C6, W0, C2, C7, W1, C10, C11, W4, C12, W5, E0, E1};
      7:  sink_items = {C1, C2, C6, C7, W1, C3, C8, W2, C11, C12, W5, C13, W6, E0, E1};
      8:  sink_items = {C2, C3, C7, C8, W2, C4, C9, W3, C12, C13, W6, C14, W7, E0, E1};
      9:  sink_items = {C3, C4, C8, C9, W3, C13, C14, W7, E0, E1, E2, END4};
      10: sink_items = {C5, C6, C10, C11, W4, E0, E1, END8};
      11: sink_items = {C5, C6, C10, C11, W4, C7, C12, W5, E0, E1, E2, END4};
      12: sink_items = {C6, C7, C11, C12, W5, C8, C13, W6, E0, E1, E2, END4};
      13: sink_items = {C7, C8, C12, C13, W6, C9, C14, W7, E0, E1, E2, END4};
      14: sink_items = {C8, C9, C13, C14, W7, E0, E1, END8};
      default: sink_items = {15{5'd31}};
    endcase
  endfunction
  // Entry n of cell c's list: 4x + k for local k of cell x (x = 15 + u for
  // edge io unit u), 128 + w for window wire w, or -1 past the end.
  function integer sink_entry(input integer c, input integer n);
    reg [74:0] items;
    reg [4:0]  item;
    integer    k, g, src;
    begin
      items = sink_items(c);
      item  = items[5 * (14 - n / 4) +: 5];
      k     = n % 4;
      g     = {27'd0, item} - 16;
      src   = 4 * (k / 2) + ((g % 4) ^ 2);           // the source window in row k / 2
      if (n >= 60 || item == 5'd31) sink_entry = -1;
      else if (item < 16)           sink_entry = 4 * item + k;
      else if (item >= 24)          sink_entry = 4 * ({27'd0, item} - 9) + k;   // E0-E2: cells 15-17
      else                          sink_entry = 128 + 4 * src + 2 * (g / 4) + k % 2;
    end
  endfunction
  function integer sink_count(input integer c);
    integer n;
    begin
      sink_count = 0;
      for (n = 0; n < 60; n = n + 1)
        if (sink_entry(c, n) >= 0) sink_count = n + 1;
    end
  endfunction
  // Selector width: 5 bits while the constants and entries fit in 32 values.
  function integer sink_bits(input integer c);
    sink_bits = 2 + sink_count(c) > 32 ? 6 : 5;
  endfunction

`ifdef SWITCH_GRID
  // ----------------------------------------------- switch grid (variant)
  // SWITCH_GRID replaces the windows' direct 3 x 3 reach and window wires
  // with 8 switches at the same interior intersections (switch g = window
  // g). A PE connects only to the switches at its corners; switches link to
  // their neighbours, 3 tracks each way on a horizontal link and 2 on a
  // vertical one. As in an FPGA, each switch is a switch block (its track
  // muxes) and a connection block (6 PE-output muxes); a PE sink reads only
  // the connection-block outputs of its corner switches (and the edge io
  // events). Switch g drives 16 output slots, 5 configuration bits each at
  // cfg_top [528 + 80g + 5s):
  //   s 0-2   E tracks to switch g + 1      (columns 0-2)
  //   s 3-5   W tracks to switch g - 1      (columns 1-3)
  //   s 6-7   N tracks to switch g - 4      (row 1)
  //   s 8-9   S tracks to switch g + 4      (row 0)
  //   s 10-15 connection-block outputs, read by the switch's own PEs only
  // Selector v: 0 none; 1-16 local v - 1 of the switch's cells (as a window
  // wire: v - 1 = 4m + k, cell m ascending); v >= 17 an arriving track:
  //   17-19 E tracks from switch g - 1, 20-22 W tracks from switch g + 1
  //         (E/W slots: only their own direction; N/S and CB slots: both)
  //   23-24 CB slots only: the vertical tracks arriving (row 0: N from
  //         g + 4; row 1: S from g - 4)
  // Tracks run straight or turn from E/W to N/S, never back, and CB slots
  // feed no switch: no configuration closes a combinational loop.
  // A sink's list: the CB outputs of each of its cell's switches, in
  // ascending switch and slot order, then E0, E1, E2.
  function slot_exists(input integer g, input integer s);
    slot_exists = s >= 16 ? 1'b0 :
                  s >= 10 ? 1'b1 :
                  s < 3   ? (g % 4) < 3 :
                  s < 6   ? (g % 4) > 0 :
                  s < 8   ? (g / 4) == 1 : (g / 4) == 0;
  endfunction
  function [79:0] sw_mask(input integer g);                    // the slots switch g has
    integer s;
    begin
      sw_mask = 80'd0;
      for (s = 0; s < 16; s = s + 1)
        if (slot_exists(g, s)) sw_mask[5*s +: 5] = 5'b11111;
    end
  endfunction
  // A PE touches a rectangular set of switches, in row-major order.
  // Each contributes six connection-block outputs. Compute the index
  // directly so elaboration never scans the full switch fabric per bit.
  function integer sw_cols(input integer c);
    sw_cols = (c % COLS == 0 || c % COLS == COLS - 1) ? 1 : 2;
  endfunction
  function integer sw_outputs(input integer c);
    sw_outputs = 6 * sw_cols(c) * (c / COLS == 1 ? 2 : 1);
  endfunction
  // Entry n: 256 + 16g + s for switch slot s, then the edge events.
  function integer sw_entry(input integer c, input integer n);
    integer first_row, first_col, width, g, count;
    begin
      first_row = c / COLS == 0 ? 0 : c / COLS - 1;
      first_col = c % COLS == 0 ? 0 : c % COLS - 1;
      width = sw_cols(c);
      count = sw_outputs(c);
      g = (first_row + (n / 6) / width) * (COLS - 1) + first_col + (n / 6) % width;
      if (n < count)                 sw_entry = 256 + 16 * g + 10 + n % 6;
      else if (n < count + 4 * EDGE) sw_entry = 4 * N + n - count;
      else                           sw_entry = -1;
    end
  endfunction
  function integer sw_bits(input integer c);
    sw_bits = 2 + sw_outputs(c) + 4 * EDGE > 32 ? 6 : 5;
  endfunction
`endif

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
  wire [3:0]   local_out [0:N+EDGE-1];      // cells, then the edge io units
  wire [31:0]  window_wire;
`ifdef SWITCH_GRID
`ifdef GRID15
  wire [59:0] cells_source [0:N-1];
`else
  wire [127:0] sw_out;                       // slot s of switch g at 16g + s
`endif
  // Every local the switch grid reads passes one kept cell (fabric_tap.v),
  // a named node of the routing graph for per-edge timing.
  wire [3:0]   local_tap [0:N+EDGE-1];
`endif
  localparam WORD_SLOT = 6;
  wire [59:0] word_source;
`ifndef GRID15
  wire [1:0] crc_result;
`endif
  wire [2:0] word_events;
  wire         gate_open;                    // the word port's gate sink

  // Shifter FIFO handshakes and the CRC <-> shifter link.
  wire [7:0]   rx_byte [0:N-1];
  wire [N-1:0] rx_req, rx_eop, rx_err, tx_req;
  wire [N-1:0] crc_absorb, crc_bit, crc_emit;       // shifter -> CRC
`ifdef GRID15
  wire [13:0] incoming [0:14];
  wire [2:0] crc_outputs;
`else
  wire [N-1:0] crc_tail, crc_ok;                     // CRC -> shifter
  wire [1:0]   crc_link [0:N-1];                     // {east, linked}

`endif
  // Word network configuration and its shifter endpoints.
`ifdef SWITCH_GRID
  // Held beside the word network (config_block.v, docs/CONFIG_BUS.md step
  // 3): configuration bytes [960, 976), vector bits 7680 + [0, 128).
  wire [127:0] wc;
  // With the slim word network (SLIM below) the escape settings [71:32]
  // and split order [104] have no logic, so no latches either.
  config_block #(.BASE(960), .BYTES(16),
                 .MASK({1'b1, 1'b0, {21{1'b1}}, 1'b0, {32{1'b1}}, {40{1'b0}}, {32{1'b1}}})) word_cfg(
    .strobe(cfg_strobe), .addr(cfg_addr), .data(cfg_data), .rn(cfg_rn), .q(wc));
`else
  wire [127:0] wc      = cfg_top[127:0];
`endif
  wire [3:0]   rx_cell = wc[112:109];                // shifter feeding the network (15: none)
  wire [3:0]   tx_cell = wc[116:113];                // shifter fed by the network (15: none)
`ifdef SWITCH_GRID
  // Bit 125 opts in. Existing images leave it clear.
  wire [3:0] rx2_cell = wc[125] && wc[120:117] != rx_cell ? wc[120:117] : 4'd15;
  wire [3:0] tx2_cell = wc[125] && wc[124:121] != tx_cell ? wc[124:121] : 4'd15;
`else
  wire [3:0] rx2_cell = 4'd15, tx2_cell = 4'd15;
`endif
  wire         tap_match, tap_mismatch, wn_rx_ready, wn_tx_valid;
  wire [5:0]   cmp_capture_sel = wc[122:117]; // cell*4 + local, 63 disables
  wire         cmp_capture;
  wire [15:0]  wn_tx;

  // Both streams use the same one-hot endpoint interface. Decode next
  // to the shifter, then reduce its selected reply. Non-shifters and
  // disabled endpoints contribute zero. Stream 1 carries bytes only.
  wire [9:0] stream_rx [0:1];
  wire [1:0] stream_valid, stream_ready;
  wire [N-1:0] take_rx [0:1], take_tx [0:1];
  genvar port, ep, bit_i;
  generate for (port=0; port<2; port=port+1) begin: stream_port
    wire [3:0] rx_id = port==0 ? rx_cell : rx2_cell;
    wire [3:0] tx_id = port==0 ? tx_cell : tx2_cell;
    wire [9:0] reply [0:N-1];
    for (ep=0; ep<N; ep=ep+1) begin: endpoint
      assign take_rx[port][ep] = kind(ep)==SHIFTER && rx_id==ep;
      assign take_tx[port][ep] = kind(ep)==SHIFTER && tx_id==ep;
      assign reply[ep] = {10{take_rx[port][ep]}} & {rx_err[ep],rx_eop[ep],rx_byte[ep]};
    end
    for (bit_i=0; bit_i<10; bit_i=bit_i+1) begin: lane
      wire [N-1:0] selected;
      for (ep=0; ep<N; ep=ep+1) begin: endpoint
        assign selected[ep] = reply[ep][bit_i];
      end
      assign stream_rx[port][bit_i] = |selected;
    end
    assign stream_valid[port] = |(take_rx[port] & rx_req);
    assign stream_ready[port] = |(take_tx[port] & tx_req);
  end endgenerate

  // Byte 329 belongs to the otherwise unused low configuration of T5.
  // Mask bits name shifters 6, 7, 9, 10 and 13 in ascending order.
  wire [7:0] rx_mask;
  config_block #(.BASE(329), .MASK(8'h1f)) page_cfg(
    .strobe(cfg_strobe), .rn(cfg_rn), .addr(cfg_addr), .data(cfg_data), .q(rx_mask));
  // Page zero is the existing secondary endpoint. Exactly one more
  // non-primary receiver may be assigned to page one.
  wire [14:0] members = {1'b0,rx_mask[4],2'b0,rx_mask[3:2],1'b0,rx_mask[1:0],6'b0};
  wire [14:0] extra = members & ~take_rx[0] & ~take_rx[1];
  assign page_mode = |(members & take_rx[1]) && !(|(members & take_rx[0])) &&
                     |extra && (extra & (extra-1'b1)) == 0;
  reg [7:0] other;
  always @* begin
    other = 0;
    for (integer i=0; i<15; i=i+1)
      if (extra[i]) other = other | rx_byte[i];
  end
  wire [1:0] page_ack;
  wire secondary_ready = page_mode ? page_ack[0] : wr2_ready;
  wire [7:0] page_byte;
  wire page_valid;
  page_rx #(.N(2), .W(8)) pages(
    // Stopping the fabric closes admission. A reserved byte can still
    // commit and the host can read the final counts until mesh hold.
    .clk(clk), .run(rst_n && page_mode && page_armed),
    .request(run ? {|(rx_req & extra), stream_valid[1]} : 2'b00),
    .bytes({other,stream_rx[1][7:0]}), .grant(page_ack),
    .counts(page_counts), .valid(page_valid), .ready(wr2_ready),
    .data(page_byte), .offset(page_offset));
  assign wr2_valid = page_mode ? page_valid : stream_valid[1];
  assign wr2_data = page_mode ? page_byte : stream_rx[1][7:0];

  assign rd2_ready = stream_ready[1];

  wire packet_fault, packet_reject, wait_eop, skip_crc;
  wire primary_ready = wn_rx_ready && !wait_eop;
`ifdef GRID15
  wire [7:0] policy_cfg;
  config_block #(.BASE(1105), .MASK(8'h1f)) packet_cfg(
    .strobe(cfg_strobe), .addr(cfg_addr), .data(cfg_data), .rn(cfg_rn), .q(policy_cfg));
  wire [N-1:0] rx_busy;
  genvar rb;
  generate for (rb=0; rb<N; rb=rb+1) begin: rx_monitor
    assign rx_busy[rb] = take_rx[0][rb] && local_out[rb][3];
  end endgenerate
  assign replay_enable = policy_cfg[2];
  packet_policy monitor(
    .clk(clk), .run(run), .policy(policy_cfg[4:0]), .pins(pins),
    .rx_active(|rx_busy), .valid(stream_valid[0]), .ready(wn_rx_ready), .word(stream_rx[0]),
    .tx_last(rd_valid && rd_ready && rd_data[8]),
    .wait_eop(wait_eop), .skip_crc(skip_crc), .fault(packet_fault), .reject(packet_reject),
    .retry(replay_retry), .commit(replay_commit));
`else
  assign {wait_eop, skip_crc} = 0;
  assign {packet_fault,packet_reject,replay_enable,replay_retry,replay_commit} = 5'b0;
`endif

  // ----------------------------------------------------------------- cells
  // Each cell is one tile (tile_*.v): its configuration, sink selectors, PE
  // and flags. Everything that depends on the cell number is decoded here
  // and passed in as a select, so all tiles of a kind are the same block.
  genvar c, n;
  generate for (c = 0; c < N; c = c + 1) begin: cells
    localparam COL  = c % COLS;
    localparam EAST = COL < COLS-1 ? c + 1 : c;      // neighbours (itself at an edge)
    localparam WEST = COL > 0      ? c - 1 : c;
`ifdef SWITCH_GRID
`ifdef GRID15
    localparam [0:0] NARROW = 1;
`else
    localparam [0:0] NARROW = sw_bits(c) == 5;
`endif
`else
    localparam [0:0] NARROW = sink_bits(c) == 5;
`endif
    localparam [3:0] C4 = c;

    wire cfg_sel    = cfg_addr[10:6] == {1'b0, C4};
    wire param_here = param_we && param_cell == C4;

    // The cell's source list: entry n is a local of a cell in one of its
    // windows or a window wire entering one of them (sink_items).
    wire [59:0] source;
`ifdef GRID15
    assign source = cells_source[c];
`else
    for (n = 0; n < 60; n = n + 1) begin: src
`ifdef SWITCH_GRID
      localparam integer ENTRY = sw_entry(c, n);
      if (ENTRY >= 256)    begin: w assign source[n] = sw_out[ENTRY-256]; end
      else if (ENTRY >= 0) begin: l assign source[n] = local_tap[ENTRY/4][ENTRY%4]; end
      else                 begin: z assign source[n] = 1'b0; end
`else
      localparam integer ENTRY = sink_entry(c, n);
      if (ENTRY >= 128)    begin: w assign source[n] = window_wire[ENTRY-128]; end
      else if (ENTRY >= 0) begin: l assign source[n] = local_out[ENTRY/4][ENTRY%4]; end
      else                 begin: z assign source[n] = 1'b0; end
`endif
    end

`endif
    if (c == WORD_SLOT) assign word_source = source;
    if (kind(c) == NONE) begin: empty
      assign local_out[c]    = 4'd0;
      assign seen[4*c +: 4]  = 4'd0;
    end

    if (kind(c) == TIMER) begin: timer
      // The opt-in mixed profile retains all existing resync placements.
`ifdef MIXED_TIMERS
      localparam PHASE_UNIT = (c == 3 || c == 4) ? 0 : (c == 5 || c == 12) ? 2 : 1;
`else
      localparam PHASE_UNIT = 2;
`endif
      tile_timer #(.RESYNC(PHASE_UNIT)) tile(
        .clk(clk), .rst_n(rst_n), .run(run), .loaded(loaded),
        .cfg_strobe(cfg_strobe), .cfg_sel(cfg_sel), .cfg_byte(cfg_addr[5:0]),
        .cfg_data(cfg_data), .cfg_rn(cfg_rn),
        .param_here(param_here), .param_addr(param_addr), .param_data(param_data),
        .source(source), .narrow(NARROW), .locals(local_out[c]),
        .seen_clear(seen_clear), .seen(seen[4*c +: 4]));
    end

    if (kind(c) == LOGIC) begin: logic_
`ifdef GRID15
      tile_logic #(.PAIRED_LUTS(1)) tile(
`else
      tile_logic tile(
`endif
        .clk(clk), .rst_n(rst_n), .run(run),
        .cfg_strobe(cfg_strobe), .cfg_sel(cfg_sel), .cfg_byte(cfg_addr[5:0]),
        .cfg_data(cfg_data), .cfg_rn(cfg_rn),
        .param_here(param_here), .param_data(param_data),
        .source(source), .narrow(NARROW), .locals(local_out[c]),
        .seen_clear(seen_clear), .seen(seen[4*c +: 4]));
    end

    if (kind(c) == SHIFTER) begin: shifter
`ifdef GRID15
      wire [7:0] returns;
      config_block #(.BASE(64*c+4)) return_cfg(
        .strobe(cfg_strobe), .addr(cfg_addr), .data(cfg_data), .rn(cfg_rn), .q(returns));
      wire [15:0] choices = {incoming[c], 2'b10};
      wire tail_in = choices[returns[3:0]];
      wire ok_in = returns[7:4] == 0 || choices[returns[7:4]] ||
                   (take_rx[0][c] && skip_crc);
      tile_shifter #(.BYTE_ONLY(c != 7)) tile(
`else
      // The linked CRC: the one east with link 01, or the one west with 11.
      localparam CRC_E = EAST != c && kind(EAST) == CRC;
      localparam CRC_W = WEST != c && kind(WEST) == CRC;
      wire east_link = CRC_E && crc_link[EAST] == 2'b01;
      wire west_link = CRC_W && crc_link[WEST] == 2'b11;
      wire tail_in   = east_link ? crc_tail[EAST] : west_link ? crc_tail[WEST] : 1'b0;
      wire ok_in     = east_link ? crc_ok[EAST]   : west_link ? crc_ok[WEST]   : 1'b1;
      tile_shifter tile(
`endif
        .clk(clk), .rst_n(rst_n), .run(run), .loaded(loaded),
        .cfg_strobe(cfg_strobe), .cfg_sel(cfg_sel), .cfg_byte(cfg_addr[5:0]),
        .cfg_data(cfg_data), .cfg_rn(cfg_rn),
        .param_here(param_here), .param_addr(param_addr), .param_data(param_data),
        .source(source), .narrow(NARROW), .locals(local_out[c]),
        .seen_clear(seen_clear), .seen(seen[4*c +: 4]),
        .is_tx(take_tx[0][c] || take_tx[1][c]), .is_rx(take_rx[0][c] || take_rx[1][c] || (page_mode && extra[c])),
        .wn_tx_valid(take_tx[1][c] ? rd2_valid : wn_tx_valid),
        .wn_tx(take_tx[1][c] ? rd2_data : wn_tx[8:0]),
        .wn_rx_ready(take_rx[1][c] ? secondary_ready :
                     page_mode && extra[c] ? page_ack[1] : primary_ready),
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

`ifndef GRID15
    if (kind(c) == CRC) begin: crc
      // Link inputs from the shifters beside it, {east, west}.
      localparam HAS_E = EAST != c && kind(EAST) == SHIFTER;
      localparam HAS_W = WEST != c && kind(WEST) == SHIFTER;
      tile_crc tile(
        .clk(clk), .rst_n(rst_n), .run(run), .loaded(loaded),
        .cfg_strobe(cfg_strobe), .cfg_sel(cfg_sel), .cfg_byte(cfg_addr[5:0]),
        .cfg_data(cfg_data), .cfg_rn(cfg_rn),
        .param_here(param_here), .param_addr(param_addr), .param_data(param_data),
        .source(source), .narrow(NARROW), .locals(crc_result),
        .link_absorb({HAS_E ? crc_absorb[EAST] : 1'b0, HAS_W ? crc_absorb[WEST] : 1'b0}),
        .link_bit   ({HAS_E ? crc_bit[EAST]    : 1'b0, HAS_W ? crc_bit[WEST]    : 1'b0}),
        .link_emit  ({HAS_E ? crc_emit[EAST]   : 1'b0, HAS_W ? crc_emit[WEST]   : 1'b0}),
        .crc_link(crc_link[c]), .crc_tail(crc_tail[c]), .crc_ok(crc_ok[c]));
    end else begin: no_crc
      assign crc_link[c] = 2'b00;
      assign crc_tail[c] = 1'b0;
      assign crc_ok[c]   = 1'b0;
    end
`endif
  end endgenerate

  // ---------------------------------------------------------- window wires
  // Wire w = 4h + 2r + t leaves window h for the window two columns over in
  // row r. Selector v picks local v - 1 of window h (0: none).
  genvar h, m, k;
  generate for (h = 0; h < 8; h = h + 1) begin: window
    wire [15:0] locals;
    for (m = 0; m < 4; m = m + 1) begin: member
      localparam CELL = win_cell(h, m);
      assign locals[4*m +: 4] = local_out[CELL];
    end
    for (k = 0; k < 4; k = k + 1) begin: wire_out
      wire [4:0] v = cfg_top[128 + 5*(4*h+k) +: 5];
      wire [3:0] i = v[3:0] - 4'd1;                  // v in 1..16 -> local 0..15
      assign window_wire[4*h+k] = v != 5'd0 && v <= 5'd16 ? locals[i] : 1'b0;
    end
  end endgenerate

`ifdef SWITCH_GRID
  // ------------------------------------------------- switches (variant)
  // The window wires above are unconfigured here (cfg_top [128, 288) holds
  // no latches) and nothing reads them; see the switch grid note above.
  genvar sg, ss, lt;
  generate for (lt = 0; lt < 4 * (N + EDGE); lt = lt + 1) begin: local_tap_
    fabric_tap tap(.a(local_out[lt / 4][lt % 4]), .x(local_tap[lt / 4][lt % 4]));
  end endgenerate
`ifdef GRID15
  // Physical switch index -> stable software cell ID. The CRCs tap switches 7 and 3.
  // The main engine also taps the northbound channel from switch 11.
  function integer owner(input integer g);
    case (g)
      0: owner=0;   1: owner=1;   2: owner=5;   3: owner=4;   4: owner=10;
      5: owner=8;   6: owner=2;   7: owner=3;   8: owner=9;   9: owner=13;
     10: owner=6;  11: owner=7;  12: owner=12; 13: owner=11; 14: owner=14;
      default: owner=-1;
    endcase
  endfunction

  wire [209:0] links /* verilator split_var */;
  // CRC taps five signals and injects three. It owns no track or switch.
  localparam CRC_SITE = 7;

  // T4 owns switch 3. Its timer starts at byte 24, leaving 0..19 free.
  localparam AUX_SITE = 3;
  localparam AUX_W = 32;
  wire [19:0] aux_sel;
  wire [23:0] aux_cfg;
  config_block #(.BASE(64*4+4), .BYTES(3), .MASK(24'h0fffff)) aux_inputs_cfg(
    .strobe(cfg_strobe), .addr(cfg_addr), .data(cfg_data), .rn(cfg_rn), .q(aux_cfg));
  assign aux_sel = aux_cfg[19:0];
  wire [3:0] aux_in;
  sink_mux #(.SINKS(4)) aux_inputs(.sel({28'd0,aux_sel}), .narrow(1'b1),
    .source(cells_source[owner(AUX_SITE)]), .sinks(aux_in));
  wire [3*AUX_W-1:0] aux_params;
  config_block #(.BASE(64*4+8), .BYTES(3*AUX_W/8)) aux_param_cfg(
    .strobe(cfg_strobe), .addr(cfg_addr), .data(cfg_data), .rn(cfg_rn), .q(aux_params));
  wire [2:0] aux_outputs;
  wire aux_match, main_match;
  assign aux_outputs[0] = aux_match && !packet_reject;
  assign crc_outputs[0] = main_match && !packet_reject;
  crc_aux #(.W(AUX_W)) aux_crc(
    .clk(clk), .rst_n(rst_n), .run(run),
    .restart(aux_in[0]), .absorb(aux_in[1]), .emit(aux_in[2]), .data(aux_in[3]),
    .poly(aux_params[0 +: AUX_W]), .seed(aux_params[AUX_W +: AUX_W]),
    .residue(aux_params[2*AUX_W +: AUX_W]),
    .match(aux_match), .raw(aux_outputs[1]), .serial(aux_outputs[2]));

  wire [31:0] cb_cfg;
  config_block #(.BASE(64*3+8), .BYTES(4), .MASK(32'h01ffffff)) cb_config(
    .strobe(cfg_strobe), .addr(cfg_addr), .data(cfg_data), .rn(cfg_rn), .q(cb_cfg));
  wire [4:0] ci;
  // A transmitter may also send restart in the same cycle as its three
  // serial events. Tap the northbound channel beside the centre switch.
  sink_mux #(.SINKS(5)) cb_inputs(.sel({23'd0,cb_cfg[24:0]}), .narrow(1'b1),
    .source({cells_source[owner(CRC_SITE)][59:4],links[14*11+6 +: 4]}), .sinks(ci));
  wire [31:0] unused_crc;
  crc_pe shared_crc(
    .clk(clk), .rst_n(rst_n), .enable(run),
    .cfg_we(loaded && param_we && param_cell == 15),
    .cfg_addr(param_addr), .cfg_data(param_data),
    .lines({29'b0,ci[4:3],29'b0,ci[2:0],1'b0}),
    .link_absorb({2{ci[1]}}), .link_bit({2{ci[3]}}), .link_emit({2{ci[2]}}),
    .out(crc_outputs[2]), .tail_out(crc_outputs[1]), .ok(main_match),
    .value(unused_crc));


  wire [11:0] row_events [0:2];
  genvar er, ev;
  generate for (er=0; er<3; er=er+1) begin: event_row
    for (ev=0; ev<12; ev=ev+1) begin: event_bit
      fabric_tap tap(.a(local_tap[N+ev/4][ev%4]), .x(row_events[er][ev]));
    end
  end endgenerate

  // Bundles E/W/N/S. Horizontal channels only continue straight.
  // Vertical channels accept horizontal turns and straight arrivals.
  generate for (sg=0; sg<15; sg=sg+1) begin: switch_
    localparam R=sg/5, X=sg%5, ID=owner(sg);
    localparam E=(X<4 ? 3 : 0), W=(X>0 ? 3 : 0), U=(R>0 ? 4 : 0);
    localparam COUNT=E+W+U+(R<2 ? 4 : 0);
    localparam SIZE=(COUNT+1)/2;
    localparam BASE=1026+(R==0 ? 0 : R==1 ? 23 : 56)+X*(R==1 ? 7 : 5)-(X>0 ? 1 : 0);
    wire [SIZE*8-1:0] sel;
    // Horizontal bundles have only seven nonzero choices. Leave the
    // fourth bit of each nibble unstored, keeping byte addresses stable.
    localparam [SIZE*8-1:0] PRESENT = {SIZE*8{1'b1}} >> (SIZE*8-COUNT*4);
    localparam [SIZE*8-1:0] HORIZ = {SIZE*2{4'b1000}} >> (SIZE*8-(E+W)*4);
    config_block #(.BASE(BASE), .BYTES(SIZE), .MASK(PRESENT & ~HORIZ)) cfg(
      .strobe(cfg_strobe), .addr(cfg_addr), .data(cfg_data), .rn(cfg_rn), .q(sel));
    wire [2:0] east, west;
    wire [3:0] north, south;
    // West boundary has no incoming neighbor. Inject stream events
    // there so each row can consume them independently of the CRC.
    if (X>0) assign east=links[14*(sg-1) +: 3]; else assign east=word_events;
    if (X<4) assign west=links[14*(sg+1)+3 +: 3]; else assign west=0;
    if (R<2) assign north=links[14*(sg+5)+6 +: 4]; else assign north=0;
    if (R>0) assign south=links[14*(sg-5)+10 +: 4]; else assign south=0;

    assign incoming[ID]={south,north,west,east};
    // Insertion muxes on the existing channels. 00 preserves the SB driver.
    wire [31:0] inject;
    if (sg==CRC_SITE || sg==AUX_SITE || kind(ID)==SHIFTER) begin: cb
      config_block #(.BASE(64*ID), .BYTES(4),
        .MASK(sg==AUX_SITE ? 32'h0ff00fff : sg==CRC_SITE ? 32'h0fffffff : sg==11 ? 32'h000fffff : 32'h00000fff)) config_(
        .strobe(cfg_strobe), .addr(cfg_addr), .data(cfg_data), .rn(cfg_rn), .q(inject));
    end else assign inject = 0;
    for (ss=0; ss<14; ss=ss+1) begin: slot
      if (ss<3 ? X<4 : ss<6 ? X>0 : ss<10 ? R>0 : R<2) begin: on
        localparam I=ss<3 ? ss : ss<6 ? E+ss-3 : ss<10 ? E+W+ss-6 : E+W+U+ss-10;
        wire [3:0] code=sel[4*I +: 4];
        wire [9:0] forward=ss<3 ? {7'd0,east} : ss<6 ? {7'd0,west} :
                           {ss<10 ? north : south,west,east};
        wire selected;
        grid_track route(.taps(local_tap[ID]), .arrivals(forward), .code(code), .result(selected));

        wire [2:0] extras = sg==CRC_SITE ? crc_outputs : sg==AUX_SITE ? aux_outputs :
          {crc_emit[ID],crc_bit[ID],crc_absorb[ID]};
        wire [3:0] drivers = {extras,selected};
        wire drive = drivers[inject[2*ss +: 2]];
        switch_track_buf tb(.a(drive), .x(links[14*sg+ss]));
      end else assign links[14*sg+ss]=1'b0;
    end
    assign cells_source[ID]={30'd0,row_events[R],incoming[ID],local_tap[ID]};
  end endgenerate
`else
  generate for (sg = 0; sg < 8; sg = sg + 1) begin: switch_
    localparam ROW = sg / 4, COL = sg % 4;
    wire [15:0] locals;
    for (m = 0; m < 4; m = m + 1) begin: member
      assign locals[4*m +: 4] = local_tap[win_cell(sg, m)];
    end
    wire [2:0] e_in, w_in;            // E tracks from the west, W from the east
    wire [1:0] v_in;                  // vertical tracks arriving
    if (COL > 0) begin: from_w assign e_in = sw_out[16*(sg-1) + 0 +: 3]; end
    else         begin: no_w   assign e_in = 3'b000; end
    if (COL < 3) begin: from_e assign w_in = sw_out[16*(sg+1) + 3 +: 3]; end
    else         begin: no_e   assign w_in = 3'b000; end
    if (ROW == 0) begin: from_s assign v_in = sw_out[16*(sg+4) + 6 +: 2]; end
    else          begin: from_n assign v_in = sw_out[16*(sg-4) + 8 +: 2]; end
    // The switch's selectors, held here (config_block.v, docs/CONFIG_BUS.md):
    // configuration bytes 1026 + 10g (vector bits 7680 + 528 + 80g), slot s
    // at bits [5s, 5s + 5); short select nets instead of wires from the store.
    wire [79:0] sel;
    config_block #(.BASE(1026 + 10*sg), .BYTES(10), .MASK(sw_mask(sg))) cfg(
      .strobe(cfg_strobe), .addr(cfg_addr), .data(cfg_data), .rn(cfg_rn), .q(sel));
    for (ss = 0; ss < 16; ss = ss + 1) begin: slot
      if (slot_exists(sg, ss)) begin: on
        wire [4:0]  v = sel[5*ss +: 5];
        wire [7:0]  arrive = ss < 3  ? {5'd0, e_in} :
                             ss < 6  ? {2'd0, w_in, 3'd0} :
                             ss < 10 ? {2'd0, w_in, e_in} :
                                       {v_in, w_in, e_in};
        wire [24:0] in = {arrive, locals, 1'b0};
        wire [31:0] inputs_ = {7'd0, in};
        // Decode the bank once for all 4 lanes. Constant inputs drop
        // out at synthesis, including every unavailable route.
        reg [3:0] lane;
        integer bank;
        always @* begin
          lane = 0;
          for (bank = 0; bank < 8; bank = bank + 1)
            lane = lane | ({4{v[4:2] == bank[2:0]}} & inputs_[bank*4 +: 4]);
        end
        wire mux = lane[v[1:0]];
        if (ss < 10) begin: track      // a kept cell per track (switch_track_buf.v)
          switch_track_buf tb(.a(mux), .x(sw_out[16*sg + ss]));
        end else begin: cb             // a named graph node (fabric_tap.v)
          fabric_tap tap(.a(mux), .x(sw_out[16*sg + ss]));
        end
      end else begin: off
        assign sw_out[16*sg + ss] = 1'b0;
      end
    end
  end endgenerate
`endif
`endif

  // ------------------------------------------------------- edge io units
  // The io functions at the edge (edge_io.v): configuration in cfg_top
  // [288, 528), their events appended to every cell's source list, their pad
  // sinks selecting from all grid locals.
`ifndef GRID15
  wire [59:0] grid_locals;
  genvar gl;
  generate for (gl = 0; gl < N; gl = gl + 1) begin: grid_local
    assign grid_locals[4*gl +: 4] = local_out[gl];
  end endgenerate
`endif
  wire [4*EDGE-1:0] edge_locals;
  genvar ge;
  generate for (ge = 0; ge < EDGE; ge = ge + 1) begin: edge_local
    assign local_out[N + ge] = edge_locals[4*ge +: 4];
  end endgenerate
  wire [7:0] edge_oe, edge_out;
`ifdef SWITCH_GRID
  // Held beside the edge io units (docs/CONFIG_BUS.md step 3): bytes
  // [996, 996 + 10*EDGE), vector bits 7680 + 288 + 80u, 76 used per unit.
  function [80*EDGE-1:0] edge_mask(input integer dummy);
    integer u;
    begin
      edge_mask = {80*EDGE{1'b0}};
      for (u = 0; u < EDGE; u = u + 1) edge_mask[80*u +: 76] = {76{1'b1}};
    end
  endfunction
  wire [80*EDGE-1:0] edge_cfg_q;
  config_block #(.BASE(996), .BYTES(10*EDGE), .MASK(edge_mask(0))) edge_cfg(
    .strobe(cfg_strobe), .addr(cfg_addr), .data(cfg_data), .rn(cfg_rn), .q(edge_cfg_q));
`else
  wire [80*EDGE-1:0] edge_cfg_q = cfg_top[288 +: 80*EDGE];
`endif
`ifdef GRID15
  // Native PE order keeps the pad selector ABI independent of placement.
  wire [4*EDGE-1:0] pad_sources;
  wire [63:0] pad_inputs;
  assign pad_inputs[1:0] = 2'b10;
  assign pad_inputs[63:62] = 2'b00;
  genvar ps, pc;
  generate for (pc=0; pc<15; pc=pc+1) begin: pad_bank
    assign pad_inputs[2+4*pc +: 4] = local_tap[pc];
  end
  for (ps=0; ps<4*EDGE; ps=ps+1) begin: pad_sink
    wire [5:0] sel = edge_cfg_q[80*(ps/4)+52+6*(ps%4) +: 6];
    reg [7:0] lane;
    integer bank;
    always @* begin
      lane = 0;
      for (bank=0; bank<8; bank=bank+1)
        lane = lane | ({8{sel[5:3]==bank[2:0]}} & pad_inputs[8*bank +: 8]);
    end
    assign pad_sources[ps] = lane[sel[2:0]];
  end endgenerate
`endif
  edge_io #(.UNITS(EDGE)) edge_(
    .clk(clk), .run(run), .cfg(edge_cfg_q),
`ifdef GRID15
    .pad_sources(pad_sources),
`else
    .grid_locals(grid_locals),
`endif
    .locals(edge_locals),
    .seen_clear(seen_clear), .seen(seen[60 +: 4*EDGE]),
    .pins(pins), .host_ev(host_ev), .pad_oe(edge_oe), .pad_out(edge_out));
`ifdef GRID15
  // Two fixed split outputs complete the eight-pad nibble interface.
  // Each takes data and enable from one northwest connection block.
  // The original six programmable drivers remain available on any pad.
  wire [31:0] split_cfg;
  config_block #(.BASE(330), .BYTES(4), .MASK(32'h1fdf1fdf)) split_config(
    .strobe(cfg_strobe), .rn(cfg_rn), .addr(cfg_addr), .data(cfg_data), .q(split_cfg));
  wire [1:0] split_use, split_data, split_enable;
  for (genvar lane=0; lane<2; lane=lane+1) begin: split_driver
    localparam CELL_ID = owner(lane);
    wire [31:0] sources = {12'd0, incoming[CELL_ID], local_tap[CELL_ID], 2'b10};
    wire [15:0] cfg = split_cfg[16*lane+:16];
    assign split_use[lane] = cfg[7];
    assign split_data[lane] = sources[cfg[4:0]] ^ cfg[6];
    assign split_enable[lane] = run && sources[cfg[12:8]];
  end
`endif
  always @* begin
    pad_oe  = edge_oe;
    pad_out = edge_out;
`ifdef GRID15
    for (integer j=0; j<2; j=j+1) begin
      if (split_use[j]) begin
        pad_oe[6+j]  = split_enable[j];
        pad_out[6+j] = split_data[j];
      end
    end
`endif
  end

  // Word-network endpoint. The gate keeps the former sixth sink's address
  // and routing reach. These bits have exactly one owner, outside the PE.
  generate if (1) begin: word_port
`ifdef GRID15
    localparam WIDTH = 5;
    wire [7:0] gate_cfg;
    config_block #(.BASE(64*WORD_SLOT+8), .MASK(8'h1f)) gate_config(
      .strobe(cfg_strobe), .addr(cfg_addr), .data(cfg_data), .rn(cfg_rn), .q(gate_cfg));
    wire [47:0] gate_sel = {43'd0, gate_cfg[4:0]};
`else
    localparam WIDTH = 6;
    localparam OFFSET = 5*WIDTH - 24;
    wire [15:0] gate_cfg;
    config_block #(.BASE(64*WORD_SLOT+27), .BYTES(2),
                   .MASK(((16'd1 << WIDTH)-1'b1) << OFFSET)) gate_config(
      .strobe(cfg_strobe), .addr(cfg_addr), .data(cfg_data), .rn(cfg_rn), .q(gate_cfg));
    wire [47:0] gate_sel = {{(48-WIDTH){1'b0}}, gate_cfg[OFFSET +: WIDTH]};
`endif
    sink_mux #(.SINKS(1)) gate(.sel(gate_sel), .narrow(WIDTH==5),
                               .source(word_source), .sinks(gate_open));

    wire [2:0] status = {tap_mismatch, tap_match, rd_valid};
    for (k=0; k<3; k=k+1) begin: event_
      fabric_tap tap(.a(status[k]), .x(word_events[k]));
    end
`ifndef GRID15
    // Preserve the old local IDs for pad, capture and host seen selectors.
    wire [7:0] alias_cfg;
    config_block #(.BASE(64*WORD_SLOT+59), .BYTES(1), .MASK(8'h04)) alias_config(
      .strobe(cfg_strobe), .addr(cfg_addr), .data(cfg_data), .rn(cfg_rn), .q(alias_cfg));
    wire [3:0] published = {word_events[2:1], alias_cfg[2] ? crc_result[1] : word_events[0],
                            crc_result[0]};
    assign local_out[WORD_SLOT] = published;
    reg [3:0] sticky;
    always @(posedge clk)
      if (!run || seen_clear) sticky <= 4'd0;
      else                    sticky <= sticky | published;
    assign seen[4*WORD_SLOT +: 4] = sticky;
`endif
  end endgenerate

  // ---------------------------------------------------------- word network
  // wc: sink selects [31:0]; escape match0, match1, byte, repl0, repl1
  // [71:32]; compare value [87:72] and mask [103:88]; split msb-first [104];
  // compare-tap source [108:105]; rx cell [112:109]; tx cell [116:113].
  genvar cc;
  wire [N-1:0] cmp_capture_cell;
  generate for (cc = 0; cc < N; cc = cc + 1) begin: capture_decode
    assign cmp_capture_cell[cc] = (cmp_capture_sel[5:2] == cc) &&
                                     local_out[cc][cmp_capture_sel[1:0]];
  end endgenerate
  assign cmp_capture = |cmp_capture_cell;
  wire       cmp_match, st_ready, cap_ready, valid_config;
`ifdef SWITCH_GRID
  word_network #(.SLIM(1)) words(      // only the routes the compiler emits (word_network.v)
`else
  word_network words(
`endif
    .clk(clk), .rst_n(rst_n), .sel(wc[31:0]),
    .esc_match0(wc[39:32]), .esc_match1(wc[47:40]), .esc_byte(wc[55:48]),
    .esc_repl0(wc[63:56]), .esc_repl1(wc[71:64]),
    .cmp_value(wc[87:72]), .cmp_mask(wc[103:88]),
    .cmp_dynamic(wc[127]),
    .cmp_capture(cmp_capture),
    .gate_open(gate_open), .cmp_match(cmp_match),
    .split_msb_first(wc[104]), .tap_sel(wc[108:105]),
    .tap_match(tap_match), .tap_mismatch(tap_mismatch),
    .rd_data(rd_data), .rd_valid(rd_valid), .rd_ready(rd_ready),
    .rx_data({6'd0, stream_rx[0][9] | packet_fault, stream_rx[0][8:0]}), .rx_valid(stream_valid[0] && !wait_eop),
    .rx_ready(wn_rx_ready),
    .st_data(16'd0), .st_valid(1'b0), .st_ready(st_ready),
    .cap_data(16'd0), .cap_valid(1'b0), .cap_ready(cap_ready),
    .wr_data(wr_data), .wr_valid(wr_valid), .wr_ready(wr_ready),
    .tx_data(wn_tx), .tx_valid(wn_tx_valid), .tx_ready(stream_ready[0]),
    .valid_config(valid_config));
endmodule


// Primary receive stream. Byte metadata stays in lockstep with the writer.
// The decision is registered before it qualifies a programmable CRC match.
module packet_policy(
  input wire clk, run,
  input wire [4:0] policy,
  input wire [7:0] pins,
  input wire rx_active, valid, ready,
  input wire [9:0] word,
  input wire tx_last,
  output wire fault, wait_eop, skip_crc,
  output reg reject,
  output reg retry, commit
);
  // These stages are identical to the edge I/O sampling bank and merge
  // during flattened synthesis. Never decode asynchronous pads directly.
  reg [7:0] meta, sync;
  always @(posedge clk) begin
    meta <= pins;
    sync <= meta;
  end
  wire [1:0] pair = sync[2*policy[4:3] +: 2];
  wire illegal = policy[0] && rx_active && (&pair);
  wire usb = policy[1];
  wire [7:0] data = word[7:0];
  wire last = word[8];
  reg failed;
  reg [3:0] count;
  reg [1:0] pid;
  localparam OTHER=0, DATA=1, HANDSHAKE=2, TOKEN=3;
  // Low-speed USB at 50 MHz: normal SE0 lasts about 66 clocks.
  // Wait for 48 before publishing EOP. SE0 seen for 16 clocks while the
  // shifter is still assembling a byte indicates a truncated final word.
  reg [5:0] low;
  // Preserve the measured width if the writer stalls past the return to J.
  wire holding_end = valid && last;
  wire se0 = pair == 0;
  always @(posedge clk)
    if (!run || (!se0 && !holding_end)) low <= 0;
    else if (se0 && low < 48) low <= low + 1'b1;
  wire early_end = usb && rx_active && low >= 16;
  assign wait_eop = usb && valid && last && se0 && low < 48;
  wire take = valid && ready && !wait_eop;
  assign skip_crc = usb && (count < 2 || pid != DATA);
  wire header_bad = (count == 0 && data != 8'h80) ||
                    (count == 1 && data[7:4] != ~data[3:0]);
  // Count excludes the current byte. A handshake ends on the PID itself.
  wire size_bad = count == 0 ||
                  (count == 1 && data[1:0] != 2'b10) ||
                  (count > 1 && (pid == HANDSHAKE || (pid == TOKEN && count != 3) ||
                                (pid == DATA && (count < 3 || count > 11))));
  wire invalid = failed || illegal || early_end || word[9] || (usb && header_bad);
  assign fault = policy[0] && last && (invalid || (usb && (size_bad || low < 48)));

  // The IN endpoint sees its own data on the receive pair. Only the next
  // packet can acknowledge that transmission. Another IN triggers refill
  // at token EOP, before the ordinary turnaround samples reader availability.
  reg echo_pending, awaiting_ack;
  wire ack = count == 1 && data == 8'hd2 && !fault;
  always @(posedge clk) begin
    retry <= 0;
    commit <= 0;
    if (!run) begin
      failed <= 0;
      count <= 0;
      pid <= OTHER;
      reject <= 0;
      echo_pending <= 0;
      awaiting_ack <= 0;
    end else begin
      if (illegal || early_end || (usb && valid && last && !se0 && low < 48))
        failed <= 1;
      // Suppress a reply until the final byte has actually transferred.
      if (usb && holding_end) reject <= 1;
      if (policy[2] && tx_last) echo_pending <= 1;
      if (take) begin
        if (count == 1) begin
          case (data[1:0])
            2'b01: pid <= TOKEN;
            2'b11: pid <= DATA;
            2'b10: pid <= HANDSHAKE;
            default: pid <= OTHER;
          endcase
        end
        if (last) begin
          count <= 0;
          failed <= 0;
          reject <= usb && fault;
          if (awaiting_ack) begin
            commit <= ack;
            retry <= !ack;
            awaiting_ack <= 0;
          end else if (echo_pending) begin
            echo_pending <= 0;
            awaiting_ack <= pid == DATA && !fault;
            retry <= pid != DATA || fault;
          end
        end else begin
          // Release the previous verdict before the next data CRC is read.
          reject <= 0;
          failed <= invalid;
          if (count != 15) count <= count + 1;
        end
      end
    end
  end
endmodule

`default_nettype wire

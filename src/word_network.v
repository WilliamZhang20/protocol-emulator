`default_nettype none
// =============================================================================
// word_network: the word path. A small switch of 16-bit valid/ready
// channels between the chip's word endpoints and five word stages. A word
// moves on a channel when valid && ready.
//
// Sources (a sink's select value):        Sinks (select index):
//   0 none                                  0 writer (to SRAM)
//   1 reader     (from SRAM)                1 shifter tx
//   2 shifter rx                            2 escape.in
//   3 shifter status                        3 compare.in
//   4 timer capture                         4 gate.in
//   5 escape.out                            5 split.in
//   6 compare.out                           6 interleave.a
//   7 gate.out                              7 interleave.b
//   8 split.out
//   9 interleave.out
//
// Each sink's 4-bit select (sel[4k +: 4]) picks its source from that sink's
// reach list (REACH_*, below; not all-to-all), and a source may feed at most
// one sink. valid_config is low otherwise, and then nothing moves, so a word
// is never duplicated or lost. Every stage registers its output, and its
// input ready depends only on its own registers, so no selection can close
// a combinational loop.
//
// The compare tap watches source tap_sel's handshakes (it takes nothing)
// and pulses tap_match or tap_mismatch one clock after each word, against
// cmp_value/cmp_mask.
// =============================================================================
module word_network #(
  // SLIM (the switch grid, mesh.v): only the routes the compiler emits
  // (backend/mapping/router.py words: writer <- rx | gate, gate <- rx,
  // tx <- reader, and the compare tap with its learned value) are built.
  // The escape, compare, split and interleave stages, which no compiled
  // program configures (the compiler does not lower stream stages), and the
  // reach to them are left out; a select naming them makes valid_config low,
  // so nothing moves, as for any select outside a reach list. cmp_match
  // (the compare stage's) reads 0. SLIM 0 is the full network, unchanged.
  parameter SLIM = 0
) (
  input  wire        clk,
  input  wire        rst_n,
  input  wire [31:0] sel,              // 8 sinks x 4 bits
  output wire        valid_config,
  // stage settings
  input  wire [7:0]  esc_match0,
  input  wire [7:0]  esc_match1,
  input  wire [7:0]  esc_byte,
  input  wire [7:0]  esc_repl0,
  input  wire [7:0]  esc_repl1,
  input  wire [15:0] cmp_value,
  input  wire [15:0] cmp_mask,
  input  wire        cmp_dynamic,       // enable a learned compare value
  input  wire        cmp_capture,       // capture the selected tap word on its handshake
  input  wire        split_msb_first,
  // bits to and from the mesh
  input  wire        gate_open,
  output wire        cmp_match,
  input  wire [3:0]  tap_sel,
  output reg         tap_match,
  output reg         tap_mismatch,
  // endpoints
  input  wire [15:0] rd_data,  input  wire rd_valid,  output wire rd_ready,
  input  wire [15:0] rx_data,  input  wire rx_valid,  output wire rx_ready,
  input  wire [15:0] st_data,  input  wire st_valid,  output wire st_ready,
  input  wire [15:0] cap_data, input  wire cap_valid, output wire cap_ready,
  output wire [15:0] wr_data,  output wire wr_valid,  input  wire wr_ready,
  output wire [15:0] tx_data,  output wire tx_valid,  input  wire tx_ready
);
  localparam NSRC = 10, NSINK = 8;

  // Reach lists (bit s = source s may feed this sink), from the shipped
  // programs.
  localparam [NSRC-1:0] REACH_WR   = SLIM ? 10'b0010000100 : 10'b1111010100,  // rx capture compare gate split interleave
                        REACH_TX   = SLIM ? 10'b0000000010 : 10'b0001100010,  // reader escape compare
                        REACH_ESC  = SLIM ? 10'b0000000000 : 10'b0000000010,  // reader
                        REACH_CMP  = SLIM ? 10'b0000000000 : 10'b0000100110,  // reader rx escape
                        REACH_GATE = SLIM ? 10'b0000000100 : 10'b0001000100,  // rx compare
                        REACH_SPL  = SLIM ? 10'b0000000000 : 10'b0000010100,  // rx capture
                        REACH_ILA  = SLIM ? 10'b0000000000 : 10'b0011000100,  // rx compare gate
                        REACH_ILB  = SLIM ? 10'b0000000000 : 10'b0000001000;  // status
  // A source some sink can take (SLIM: none, reader, rx, gate).
  localparam [NSRC-1:0] LIVE = REACH_WR | REACH_TX | REACH_ESC | REACH_CMP | REACH_GATE |
                               REACH_SPL | REACH_ILA | REACH_ILB | 10'b1;
  wire [NSRC-1:0] reach [0:NSINK-1];
  assign reach[0] = REACH_WR;   assign reach[1] = REACH_TX;
  assign reach[2] = REACH_ESC;  assign reach[3] = REACH_CMP;
  assign reach[4] = REACH_GATE; assign reach[5] = REACH_SPL;
  assign reach[6] = REACH_ILA;  assign reach[7] = REACH_ILB;

  // Source channels (sd/sv/sr) and sink channels (kd/kv/kr).
  wire [15:0]      sd [0:NSRC-1];
  wire [NSRC-1:0]  sv, sr;
  wire [15:0]      kd [0:NSINK-1];
  wire [NSINK-1:0] kv, kr;
  reg [15:0] learned_cmp_value;
  reg         learned_cmp_valid;
  wire [15:0] cmp_value_active = cmp_dynamic && learned_cmp_valid ? learned_cmp_value : cmp_value;

  assign sd[0] = 16'd0;    assign sv[0] = 1'b0;
  assign sd[1] = rd_data;  assign sv[1] = rd_valid;  assign rd_ready  = sr[1];
  assign sd[2] = rx_data;  assign sv[2] = rx_valid;  assign rx_ready  = sr[2];
  assign sd[3] = st_data;  assign sv[3] = st_valid;  assign st_ready  = sr[3];
  assign sd[4] = cap_data; assign sv[4] = cap_valid; assign cap_ready = sr[4];

  assign wr_data = kd[0]; assign wr_valid = kv[0]; assign kr[0] = wr_ready;
  assign tx_data = kd[1]; assign tx_valid = kv[1]; assign kr[1] = tx_ready;

  // ---- switch ---------------------------------------------------------------
  genvar k, s;
  generate for (k = 0; k < NSINK; k = k + 1) begin : sinks
    wire [3:0] pick = sel[4*k +: 4];
    // The slim gate can only accept RX. Its input is sampled on kv[4],
    // so no data mux is needed. Keep external data defined even when invalid.
    if (SLIM && k == 4) begin : direct_rx
      assign kd[k] = rx_data;
    end else begin : selected
      assign kd[k] = pick < NSRC && LIVE[pick] ? sd[pick] : 16'd0;
    end
    assign kv[k] = pick < NSRC && pick != 0 && LIVE[pick] && sv[pick] && valid_config && reach[k] != 0;
  end endgenerate

  // A source's ready is the ready of the (single) sink that selected it.
  generate for (s = 0; s < NSRC; s = s + 1) begin : sources
    wire [NSINK-1:0] mine;
    for (k = 0; k < NSINK; k = k + 1) begin : m
      assign mine[k] = reach[k][s] && sel[4*k +: 4] == s;
    end
    assign sr[s] = s != 0 && valid_config && |(mine & kr);
  end endgenerate

  // valid_config: every select in range and in its reach list, and each
  // nonzero source selected at most once.
  reg ok;
  integer a, b;
  always @(*) begin
    ok = 1'b1;
    for (a = 0; a < NSINK; a = a + 1) begin
      if (sel[4*a +: 4] >= NSRC)                                  ok = 1'b0;
      else if (sel[4*a +: 4] != 0 && !reach[a][sel[4*a +: 4]])    ok = 1'b0;
      for (b = a + 1; b < NSINK; b = b + 1)
        // Disjoint reach lists cannot collide after the checks above.
        if (|(reach[a] & reach[b]) && sel[4*a +: 4] != 0 &&
            sel[4*a +: 4] == sel[4*b +: 4]) ok = 1'b0;
    end
  end
  assign valid_config = ok;

  generate if (!SLIM) begin : escape_stage
    // ---- escape (sink 2 -> source 5) -----------------------------------------
    // SLIP, HDLC: a byte equal to match0/match1 becomes the pair
    // {esc_byte, repl0/repl1}; any other byte passes.
    reg [15:0] e_q;
    reg        e_v, e_pend;
    reg [7:0]  e_second;
    assign kr[2] = !e_v && !e_pend;
    wire e_take = kv[2] && kr[2];
    wire e_hit0 = kd[2][7:0] == esc_match0;
    wire e_hit1 = kd[2][7:0] == esc_match1;
    always @(posedge clk) begin
      if (!rst_n) begin
        e_v    <= 1'b0;
        e_pend <= 1'b0;
      end else begin
        if (e_v && sr[5]) begin
          if (e_pend) begin
            e_q    <= {8'd0, e_second};
            e_pend <= 1'b0;
          end else
            e_v <= 1'b0;
        end
        if (e_take) begin
          e_v <= 1'b1;
          if (e_hit0 || e_hit1) begin
            e_q      <= {8'd0, esc_byte};
            e_second <= e_hit0 ? esc_repl0 : esc_repl1;
            e_pend   <= 1'b1;
          end else
            e_q <= kd[2];
        end
      end
    end
    assign sd[5] = e_q;
    assign sv[5] = e_v;
  end else begin : no_escape_stage
    assign kr[2] = 1'b0;
    assign sd[5] = 16'd0;
    assign sv[5] = 1'b0;
  end endgenerate

  generate if (!SLIM) begin : compare_stage
    // ---- compare (sink 3 -> source 6) ----------------------------------------
    // Passes every word; cmp_match is ((word ^ value) & mask) == 0 for the
    // last word taken, held until the next.
    reg [15:0] c_q;
    reg        c_v, c_m;
    assign kr[3] = !c_v;
    always @(posedge clk) begin
      if (!rst_n) begin
        c_v <= 1'b0;
        c_m <= 1'b0;
      end else begin
        if (c_v && sr[6]) c_v <= 1'b0;
        if (kv[3] && kr[3]) begin
          c_q <= kd[3];
          c_v <= 1'b1;
          c_m <= ((kd[3] ^ cmp_value_active) & cmp_mask) == 0;
        end
      end
    end
    assign sd[6]     = c_q;
    assign sv[6]     = c_v;
    assign cmp_match = c_m;
  end else begin : no_compare_stage
    assign kr[3] = 1'b0;
    assign sd[6] = 16'd0;
    assign sv[6] = 1'b0;
    assign cmp_match = 1'b0;
  end endgenerate

  // ---- gate (sink 4 -> source 7) -------------------------------------------
  // A word taken while gate_open is high passes; otherwise it is consumed
  // and dropped.
  reg [15:0] g_q;
  reg        g_v;
  assign kr[4] = !g_v;
  always @(posedge clk) begin
    if (!rst_n)
      g_v <= 1'b0;
    else begin
      if (g_v && sr[7]) g_v <= 1'b0;
      if (kv[4] && kr[4] && gate_open) begin
        g_q <= kd[4];
        g_v <= 1'b1;
      end
    end
  end
  assign sd[7] = g_q;
  assign sv[7] = g_v;

  generate if (!SLIM) begin : split_stage
    // ---- split (sink 5 -> source 8) ------------------------------------------
    // A 16-bit word becomes two bytes, low first (or high first).
    reg [7:0]  p_hold;
    reg [15:0] p_q;
    reg        p_v, p_pend;
    assign kr[5] = !p_v && !p_pend;
    always @(posedge clk) begin
      if (!rst_n) begin
        p_v    <= 1'b0;
        p_pend <= 1'b0;
      end else begin
        if (p_v && sr[8]) begin
          if (p_pend) begin
            p_q    <= {8'd0, p_hold};
            p_pend <= 1'b0;
          end else
            p_v <= 1'b0;
        end
        if (kv[5] && kr[5]) begin
          p_v    <= 1'b1;
          p_pend <= 1'b1;
          p_q    <= {8'd0, split_msb_first ? kd[5][15:8] : kd[5][7:0]};
          p_hold <= split_msb_first ? kd[5][7:0] : kd[5][15:8];
        end
      end
    end
    assign sd[8] = p_q;
    assign sv[8] = p_v;
  end else begin : no_split_stage
    assign kr[5] = 1'b0;
    assign sd[8] = 16'd0;
    assign sv[8] = 1'b0;
  end endgenerate

  generate if (!SLIM) begin : interleave_stage
    // ---- interleave (sinks 6, 7 -> source 9) ---------------------------------
    // One word from a, then one from b, repeating (e.g. a tag after each byte).
    reg [15:0] i_q;
    reg        i_v, i_turn;
    assign kr[6] = !i_v && !i_turn;
    assign kr[7] = !i_v &&  i_turn;
    always @(posedge clk) begin
      if (!rst_n) begin
        i_v    <= 1'b0;
        i_turn <= 1'b0;
      end else begin
        if (i_v && sr[9]) i_v <= 1'b0;
        if (kv[6] && kr[6]) begin
          i_q    <= kd[6];
          i_v    <= 1'b1;
          i_turn <= 1'b1;
        end else if (kv[7] && kr[7]) begin
          i_q    <= kd[7];
          i_v    <= 1'b1;
          i_turn <= 1'b0;
        end
      end
    end
    assign sd[9] = i_q;
    assign sv[9] = i_v;
  end else begin : no_interleave_stage
    assign kr[6] = 1'b0;
    assign kr[7] = 1'b0;
    assign sd[9] = 16'd0;
    assign sv[9] = 1'b0;
  end endgenerate

  // ---- compare tap ---------------------------------------------------------
  wire t_take = tap_sel != 0 && tap_sel < NSRC && LIVE[tap_sel] && sv[tap_sel] && sr[tap_sel];
  wire t_hit  = ((sd[tap_sel] ^ cmp_value_active) & cmp_mask) == 0;
  always @(posedge clk) begin
    tap_match    <= rst_n && t_take &&  t_hit;
    tap_mismatch <= rst_n && t_take && !t_hit;
  end

  // A program may learn a value from any selected tap handshake by driving
  // cmp_capture from a fabric signal. This primitive has no protocol state:
  // the program chooses the event, width, mask and subsequent response.
  // The capture is registered first (cap_q, cap_byte) and learned a clock
  // later: cmp_capture comes from any fabric local and t_take from the
  // handshake of a shifter anywhere on the chip, and together they do not
  // also fit the learned value's enable in one slow-corner cycle (7cda0c3:
  // -0.84 ns). The learned value is in place two clocks after the
  // captured word's handshake, before the tap's next word.
  reg       cap_q;
  reg [7:0] cap_byte;
  always @(posedge clk) begin
    cap_q    <= rst_n && cmp_dynamic && cmp_capture && t_take;
    cap_byte <= sd[tap_sel][7:0];
  end
  always @(posedge clk) begin
    if (!rst_n) begin
      learned_cmp_value <= 16'd0;
      learned_cmp_valid <= 1'b0;
    end else if (cap_q) begin
      learned_cmp_value <= {8'd0, cap_byte};
      learned_cmp_valid <= 1'b1;
    end
  end
endmodule
`default_nettype wire

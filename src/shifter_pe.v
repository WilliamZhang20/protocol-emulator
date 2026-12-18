`default_nettype none
// =============================================================================
// shifter_pe: the shifter cell. Emits and captures one framed word:
//   [pre bits][data bits][optional parity][post bits]
// The frame index advances on the shift line; the input line is captured on
// the sample line. Data bits land in rx_data at their natural bit position,
// so an 8-bit word is always rx_data[7:0] regardless of bit order. Parity and
// post bits (UART stop, I2C ACK) are captured into post_cap, newest in bit 0.
//
// `lines` carries the cell's fabric inputs: lines 0-31 are pulses, 32-63
// levels; each *line or *level field below picks one of them by index
// (line 0 is constant 0).
//
// Registers (16-bit, written through the host parameter port):
//   0 data   transmit word (ignored while active)
//   1 frame  [3:0] len-1  [5:4] pre count  [6] pre value
//            [8:7] post count  [9] post value
//            [11:10] parity: 0 none, 1 even, 2 odd
//            [12] msb first  [13] lead (first shift presents bit 0)
//            [14] end on sample  [15] idle level
//   2 step   [5:0] shift line  [11:6] sample line  [12] sample one clock after shift
//   3 io     [5:0] start line  [10:6] input level (lines 32-63)
//            [11] auto pull TX FIFO  [12] auto push RX FIFO
//            [13] CRC tag: with end lookahead, the eop byte is tagged err
//            when the linked CRC fails its check (crc_ok low; Ethernet's
//            FCS, taken as the end is seen, after the frame's last bit)
//   4 burst  [4:0] burst-end level (lines 32-63)  [5] burst mode
//            [6] a pulled byte tagged eop also ends the burst
//            [12:7] abort line: while it is high the cell is idle and a
//            frame in progress is dropped without a word pulse or push
//            (e.g. carrier loss in the middle of a word); 0 never aborts
//            [13] end lookahead (receive bursts): see below
//   5 coder  [2:0] stuff run N (0: no stuffing)  [3] runs of ones (else
//            of equal bits)  [4] NRZI  [5] code the received bits (else
//            the transmitted ones)  [6] arm at the first 0
//            [7] invert tail bits  [8] word line pulses every frame bit
//            [14:9] tail length  [15] Manchester
//   6 coder  [4:0] stuffing gate level (lines 32-63)  [5] gated
//            [12:6] frame bits not given to the CRC link
//            [13] CRC link carries data bits only (no pre, parity or
//            post bits: a UART checksum such as LIN's)
//
// Bit coder (registers 5 and 6; all zero: off). It codes the bit stream
// between the frame and the pin, so the stuffing, NRZI and CRC-sequencing
// glue of USB, CAN and HDLC needs no logic cells or counters:
// - Stuffing. After N equal bits in a row (or N ones), a transmitter
//   sends one complemented bit without advancing the frame; a receiver
//   drops the sample after them, and flags the frame err (status bit 4) if
//   that sample was not the complement. A stuff position restarts the run
//   either way; in equal-bits mode the stuff bit is the first bit of the
//   next run (CAN), so N=1 there would stuff forever and is invalid (the
//   fabric refuses it). Runs carry across words, bursts
//   and back-to-back frames; they restart when the cell starts from idle.
//   Stuffing waits for the first 0 if [6] is set (CAN's SOF ends an idle
//   bus) and acts only while the gate level is high if [5] of register 6.
// - NRZI. A transmitted 0 toggles the line and a 1 keeps it; the idle
//   level is the line's starting state. A received bit is 1 when the line
//   kept its level since the previous sample (the first compares with the
//   idle level).
// - Tail. After the frame's last bit (and after the last word of a burst)
//   the transmitter sends `tail length` bits from the CRC cell, stuffed
//   like the rest, then ends. A stuff bit due after the last tail bit is
//   still sent.
// - CRC link. The cell gives the CRC cell every frame bit it codes (sent or
//   sampled, never a stuff or tail bit), from the arming 0 on and after
//   the first `register 6 [12:6]` such bits, and steps it once per tail
//   bit, over a direct registered link (the CRC cell selects it). With
//   register 6 [13] only data bits count (the skip counts data bits too).
// - Manchester (transmit, not with NRZI). The shift line ticks every half
//   bit: each bit goes out as its complement, then (at the half-bit tick)
//   as itself, so a 1 is low-high (IEEE 802.3) and every bit has a mid-bit
//   transition. Only the second tick of a bit advances the frame, so
//   stuffing, the tail and the CRC link work per bit as above.
// - Manchester receive ([15] with [5], not with NRZI). The sample line
//   ticks every half bit (shift and sample lines the same): the first
//   tick of a bit keeps the first half, the second takes the bit (the
//   second half: low-high is 1) and checks the halves differ. Equal halves
//   are a code violation: status bit 5, and the word is tagged err. Only
//   the second tick advances the frame, so stuffing, parity, post bits
//   and the CRC link work per bit.
// - Bit strobe. With [8] the word line pulses for every frame bit instead
//   of every word (an RX bit counter for CAN); FIFO pushes stay per word.
// A receiving coder needs the shift and sample lines to be the same.
//
// Status: [3:0] post bits captured, [4] stuff error, [5] Manchester
// violation, [6] the last word ended with an error (parity, post bit,
// stuffing or Manchester; set whether or not the word is pushed), [13]
// push pending, [14] overrun, [15] active.
//
// FIFO bytes carry tags. TX: a byte pulled tagged err is sent with its
// parity bit inverted (error injection). RX: an auto-pushed byte is tagged
// eop when it is the last word of a burst frame, and err when its frame
// ended with a wrong parity bit or a wrong post bit.
//
// A frame starts when the start line is high, or (start line 0 with auto
// pull) whenever the TX FIFO grants a byte. A new frame may start in the
// same cycle the previous one ends, so streams are gapless. `word` pulses at
// every word end; `stop` pulses when the shifter actually goes idle.
//
// End lookahead (burst [13], a receiving burst with auto push): a protocol
// whose end marker follows the last word (USB's SE0, a line going idle)
// cannot mark that word while it is received. With [13], a word that ends
// with the burst continuing is held, not pushed: the next word's first
// sample pushes it as is, or the burst-end level rising while it is held
// and before that sample pushes it tagged eop and ends the frame (`stop`,
// no word pulse; the partial word is dropped). Abort drops a held word.
// With Manchester receive the next word's first bit is complete at its
// second half; a code violation there (equal halves: the line stopped
// changing, 10BASE-T's end of frame) ends the burst like the end level,
// and that bit is neither data nor given to the CRC link.
//
// Burst mode: where a word's last data bit would end (the same shift or
// sample event that ends a frame), the next word starts directly at its
// first data bit, so pre, parity and post bits appear only around the
// whole burst. The next word is pulled from the TX FIFO (auto pull) or is
// the data register again. The word during which the burst-end line has
// been high (or auto pull finds the FIFO empty at its end, or, with [6],
// the word was pulled with the eop tag) is the last one; parity covers
// that word only.
// =============================================================================
module shifter_pe #(parameter TILE_LINES = 0) (
  input  wire        clk,
  input  wire        rst_n,
  input  wire        enable,
  // configuration
  input  wire        cfg_we,
  input  wire [2:0]  cfg_addr,
  input  wire [15:0] cfg_data,
  input  wire [1:0]  cfg_bank,     // contexts a write goes to
  input  wire        ctx_next,     // context active from the next cycle
  // fabric
  input  wire [63:0] lines,
  output wire        out,
  output wire        active,
  output wire        word_pulse,
  output wire        stop_pulse,
  output wire [15:0] rx_data,
  output wire [15:0] status,
  // transmit bytes (auto pull)
  output wire        pulls,        // auto pull: owns its TX source
  output wire        tx_request,
  // The TX source has a byte: a grant wherever tx_request is high. The
  // shifter reads it only under conditions that imply its own request, so
  // a source may drive either request && ready or ready.
  input  wire        tx_grant,
  input  wire [7:0]  tx_data,
  input  wire        tx_eop,
  input  wire        tx_err,
  // received bytes (auto push)
  output wire        rx_request,
  input  wire        rx_grant,
  output wire [7:0]  rx_byte,
  output wire        rx_eop,
  output wire        rx_err,
  // CRC link (registered)
  input  wire        crc_in,       // the CRC cell's output bit (tail source)
  input  wire        crc_ok,       // the CRC cell's check (receive tag)
  output wire        crc_absorb,   // absorb crc_bit ...
  output wire        crc_bit,
  output wire        crc_emit      // ... or shift out one bit
);
  reg [15:0] tx_word;
  // The end index and idle level use the next context. Bit selection
  // and capture use the current context.
  /* verilator lint_off UNUSEDSIGNAL */
  wire [15:0] frame, frame_next;
  /* verilator lint_on UNUSEDSIGNAL */
  wire [12:0] step;
  wire [13:0] io;
  wire [13:0] burst;
  wire [15:0] coder;
  wire [13:0] coder2;
  reg [15:0] rx_word;
  reg [3:0]  post_cap;
  reg        par_cap, post_wrong;    // RX framing check (see below)
  reg [4:0]  index;
  reg        active_r;
  reg        lead_wait;
  reg        push_pending;
  reg [7:0]  push_byte;
  reg        push_eop, push_err;
  reg        overrun;
  reg        out_r;
  reg        burst_end_seen;
  reg        word_eop;           // the word in flight was pulled tagged eop
  reg        word_err;           // ... or tagged err: invert its parity bit
  reg        ahead_valid;        // end lookahead: a received word held
  reg [7:0]  ahead_byte;
  reg        ahead_err;

  wire [4:0] pre_n     = {3'b0, frame[5:4]};
  wire       pre_val   = frame[6];
  wire       post_val  = frame[9];
  wire       odd_parity = frame[11];
  wire       msb_first = frame[12];
  wire       lead      = frame[13];
  wire       end_on_sample = frame[14];

  // In tile_shifter only lines 1..4 and 33..34 can be nonzero.
  // Recode at write time so each pulse mux stores three bits and each
  // level mux stores two. Preserve the special start selector zero
  // (automatic pull) separately from selecting a tied-low source.
  function automatic [2:0] pulse_sel(input [5:0] sel);
    case (sel)
      6'd0: pulse_sel = 3'd0;
      6'd1: pulse_sel = 3'd1;
      6'd2: pulse_sel = 3'd2;
      6'd3: pulse_sel = 3'd3;
      6'd4: pulse_sel = 3'd4;
      6'd33: pulse_sel = 3'd5;
      6'd34: pulse_sel = 3'd6;
      default: pulse_sel = 3'd7;
    endcase
  endfunction
  function automatic [1:0] level_sel(input [4:0] sel);
    level_sel = {sel == 5'd2, sel == 5'd1};
  endfunction
  wire [63:0] events = TILE_LINES ? {57'b0, lines[34:33], lines[4:1], 1'b0} : lines;
  wire [5:0] start_sel = io[5:0];
  wire       auto_pull = io[11];
  wire       auto_push = io[12];
  wire       burst_mode = burst[5];
  wire       eop_ahead  = burst[13] && burst[5] && io[12];
  wire       abort = events[burst[12:7]];
  wire       run   = enable && !abort;
  wire [2:0] stuff_n    = coder[2:0];
  wire       ones_run   = coder[3];
  wire       coder_rx   = coder[5];
  wire       nrzi_tx    = coder[4] && !coder_rx;
  wire       nrzi_rx    = coder[4] && coder_rx;
  wire       sof_arm    = coder[6];
  wire       tail_inv   = coder[7];
  wire       bit_strobe = coder[8];
  wire [5:0] tail_n     = coder[14:9];
  wire       manch      = coder[15] && !coder[5];
  wire       manch_rx   = coder[15] && coder[5];
  wire [6:0] skip_n     = coder2[12:6];
  wire       link_data_only = coder2[13];

  // Coder state.
  reg [2:0] run_len;     // equal bits (or ones) in a row, saturating
  reg       cur_bit;     // last coded bit, before NRZI
  reg       armed;       // stuffing and CRC link active
  reg [6:0] skip_left;   // frame bits still kept from the CRC link
  reg       mid;         // Manchester: the bit's second half is on the line
  reg       stuffing;    // TX: the current bit is a stuff bit
  reg       tailing;     // TX: the frame is sending its tail
  reg [5:0] tail_left;   // tail bits after the current one
  reg       prev_in;     // RX NRZI: line level at the previous sample
  reg       stuff_err;   // RX: a stuff bit was not the complement
  reg       first_half;  // RX Manchester: the line in the bit's first half
  reg       manch_err;   // RX Manchester: a bit with equal halves
  reg       word_bad;    // RX: the last word ended with an error (status 6)
  reg [15:0] last_word;  // RX: the last completed word (rx_data), latched with word_bad
  reg       crc_absorb_r, crc_bit_r, crc_emit_r;

  // Inclusive bounds avoid a second comparison for the last data bit.
  // Precompute the frame end from the next configuration, including
  // a same-cycle write or context switch. Maximum index is 22.
  wire idle_next = frame_next[15];
  wire [4:0] data_last_next = {3'b0, frame_next[5:4]} + {1'b0, frame_next[3:0]};
  wire [4:0] suffix_next = {3'b0, frame_next[8:7]} + {4'b0, |frame_next[11:10]};
  reg [4:0] last_index;
  always @(posedge clk)
    if (!rst_n) last_index <= 5'd0;
    else        last_index <= data_last_next + suffix_next;

  wire [4:0] data_last = pre_n + {1'b0, frame[3:0]};
  wire [4:0] parity_index = data_last + 5'd1;
  wire parity_en = |frame[11:10];
  wire [15:0] len_mask = 16'hffff >> (~frame[3:0]);
  wire in_pre = index < pre_n;
  wire in_data = !in_pre && index <= data_last;
  // Counting down from the inclusive bound gives the MSB-first address.
  wire [3:0] data_pos = msb_first ? data_last[3:0] - index[3:0] :
                                    index[3:0] - pre_n[3:0];
  wire [31:0] levels = lines[63:32];
  wire in_line = levels[io[10:6]];
  wire shift_line = active_r && events[step[5:0]];
  // Manchester: the first half-bit tick of a bit only flips the line.
  wire half_tick  = manch && shift_line && !lead_wait && !mid;
  // Manchester receive: the first half-bit sample only keeps the line.
  wire half_rx    = manch_rx && active_r && events[step[11:6]] && !lead_wait && !mid;
  wire shift_raw  = shift_line && !half_tick && !half_rx;
  wire sample_raw = active_r && events[step[11:6]] && !lead_wait && !half_rx;
  // A stuff bit is due once the run is long enough; a transmitter sends
  // it at this boundary instead of advancing, a receiver drops this
  // sample. Neither moves the frame, so they mask the shift and sample.
  wire stuff_due = stuff_n != 3'd0 && run_len >= stuff_n && armed &&
                   (!coder2[5] || levels[coder2[4:0]]);
  wire stuff_tx = !coder_rx && shift_raw && !lead_wait && stuff_due;
  wire stuff_rx = coder_rx && sample_raw && stuff_due;
  wire shift_evt  = shift_raw && !stuff_tx && !stuff_rx;
  wire sample_now = sample_raw && !stuff_rx;
  wire end_evt = end_on_sample ? sample_now : (shift_evt && !lead_wait);
  // `>=` rather than `==`: if the framing changes under a frame in progress
  // (a context switch), the frame still ends at its next end event.
  wire at_last = index >= last_index;
  // A burst continues past this word's last data bit unless the end line
  // has been seen; with auto pull it also needs the next byte.
  wire burst_want = run && burst_mode && !tailing && index == data_last && end_evt &&
                    !(burst_end_seen || levels[burst[4:0]] || (burst[6] && word_eop));
  wire burst_next = burst_want && (!auto_pull || tx_grant);
  wire frame_end_raw = run && at_last && end_evt;
  // A frame with a tail ends only after its tail bits.
  wire tail_pending = !coder_rx && tail_n != 6'd0 && (!tailing || tail_left != 6'd0);
  wire frame_end = frame_end_raw && !tail_pending;
  wire tail_step = frame_end_raw && tail_pending && !burst_next;
  wire done = frame_end && !burst_next;
  // End lookahead: the end level arrives while a word is held and before
  // the next word's first sample: the held word is the last one.
  wire ahead_viol = manch_rx && sample_now && first_half == in_line;
  wire ahead_end  = eop_ahead && ahead_valid && active_r && run && (levels[burst[4:0]] || ahead_viol);
  wire ahead_push = eop_ahead && ahead_valid && active_r && run && !ahead_end && sample_now;
  wire trigger = start_sel != 6'd0 ? events[start_sel] : auto_pull;
  wire start = run && (!active_r || done) && trigger &&
               (!auto_pull || tx_grant);
  // The received bit: NRZI-decoded (1 when the line kept its level) or as is.
  wire in_bit = nrzi_rx ? (in_line == prev_in) : in_line;
  wire [15:0] sample_mask = {15'b0, sample_now && in_data} << data_pos;
  wire [15:0] rx_next = (rx_word & ~sample_mask) | ({16{in_bit}} & sample_mask);

  // Received framing check by bit position, including this cycle's sample
  // (any number of samples per bit): the last parity sample must match the
  // data, and every post sample must equal the post value. The parity bit
  // comes after the data, so by then rx_word holds every data bit; using it
  // instead of rx_next keeps the pin and the data mux off this path.
  wire post_sample = sample_now && !in_pre && !in_data;
  wire parity_slot = parity_en && index == parity_index;
  wire par_now  = (post_sample && parity_slot) ? in_bit : par_cap;
  wire post_bad = post_wrong || (post_sample && !parity_slot && in_bit != post_val);
  wire par_bad  = frame[11:10] != 2'd0 &&
                  par_now != ((^(rx_word & len_mask)) ^ odd_parity);

  // Requested from frame_end, not done, so the grant never feeds back into
  // its own request; the two differ only when burst_want already requests.
  assign tx_request = auto_pull &&
      (burst_want || (run && (!active_r || frame_end) && trigger));
  assign rx_request = push_pending;
  assign rx_byte    = push_byte;
  assign rx_eop     = push_eop;
  assign rx_err     = push_err;
  assign out        = out_r;
  assign active     = active_r;
  assign pulls      = enable && auto_pull;

  assign stop_pulse = (done && !start) || ahead_end;
  // The word as of the last word pulse: latched at the word's end like its
  // status (word_bad), so a frame that restarts on the same clock (start
  // held high, back-to-back frames) cannot clear it before the host
  // reads it. With the bit strobe the word line pulses every bit, so the
  // live register is the word as of the last pulse.
  assign rx_data    = bit_strobe ? rx_word : last_word;
  assign status = {active_r, overrun, push_pending, 6'b0, word_bad, manch_err, stuff_err, post_cap};
  wire manch_bad = manch_rx && sample_raw && first_half == in_line;
  assign crc_absorb = crc_absorb_r;
  assign crc_bit    = crc_bit_r;
  assign crc_emit   = crc_emit_r;

  wire [12:0] step_write = TILE_LINES ? {cfg_data[12],
      3'b0, pulse_sel(cfg_data[11:6]),
      3'b0, pulse_sel(cfg_data[5:0])} : cfg_data[12:0];
  wire [13:0] io_write = TILE_LINES ? {cfg_data[13:11],
      3'b0, level_sel(cfg_data[10:6]),
      3'b0, pulse_sel(cfg_data[5:0])} : cfg_data[13:0];
  wire [13:0] burst_write = TILE_LINES ? {cfg_data[13],
      3'b0, pulse_sel(cfg_data[12:7]), cfg_data[6:5],
      3'b0, level_sel(cfg_data[4:0])} : cfg_data[13:0];
  wire [13:0] coder2_write = TILE_LINES ? {cfg_data[13:5],
      3'b0, level_sel(cfg_data[4:0])} : cfg_data[13:0];
  config_bank #(.WIDTH(16)) frame_r (.clk(clk), .rst_n(rst_n),
      .we(cfg_we && cfg_addr == 3'd1), .write_bank(cfg_bank), .data(cfg_data),
      .ctx_next(ctx_next), .value(frame), .next(frame_next));
  config_bank #(.WIDTH(13)) step_r (.clk(clk), .rst_n(rst_n),
      .we(cfg_we && cfg_addr == 3'd2), .write_bank(cfg_bank), .data(step_write),
      .ctx_next(ctx_next), .value(step), .next());
  config_bank #(.WIDTH(14)) io_r (.clk(clk), .rst_n(rst_n),
      .we(cfg_we && cfg_addr == 3'd3), .write_bank(cfg_bank), .data(io_write),
      .ctx_next(ctx_next), .value(io), .next());
  config_bank #(.WIDTH(14)) burst_r (.clk(clk), .rst_n(rst_n),
      .we(cfg_we && cfg_addr == 3'd4), .write_bank(cfg_bank), .data(burst_write),
      .ctx_next(ctx_next), .value(burst), .next());
  config_bank #(.WIDTH(16)) coder_r (.clk(clk), .rst_n(rst_n),
      .we(cfg_we && cfg_addr == 3'd5), .write_bank(cfg_bank), .data(cfg_data),
      .ctx_next(ctx_next), .value(coder), .next());
  config_bank #(.WIDTH(14)) coder2_r (.clk(clk), .rst_n(rst_n),
      .we(cfg_we && cfg_addr == 3'd6), .write_bank(cfg_bank), .data(coder2_write),
      .ctx_next(ctx_next), .value(coder2), .next());

  // Start and burst share the first data bit. A burst is always active,
  // so only a start from idle can bypass a simultaneous host write.
  wire [15:0] start_word = auto_pull ? {8'd0, tx_data} :
      (cfg_we && cfg_addr == 3'd0 && !active_r) ? cfg_data : tx_word;
  wire first_data = start_word[msb_first ? frame[3:0] : 4'd0];
  wire bit_start = pre_n != 0 ? pre_val : first_data;

  // One indexed read serves both advance and hold. Keep the current
  // position on a suppressed shift (lead, stuffing or Manchester).
  wire advance = shift_evt && !lead_wait && !at_last;
  wire [4:0] next_index = index + 5'd1;
  wire [4:0] tx_index = advance ? next_index : index;
  wire [3:0] tx_pos = msb_first ? data_last[3:0] - tx_index[3:0] :
                                 tx_index[3:0] - pre_n[3:0];
  wire tx_parity = (^(tx_word & len_mask)) ^ odd_parity ^ word_err;
  wire frame_bit = tx_index < pre_n ? pre_val :
                   tx_index <= data_last ? tx_word[tx_pos] :
                   parity_en && tx_index == parity_index ? tx_parity : post_val;
  wire bit_tail  = crc_in ^ tail_inv;
  // NRZI: a 0 toggles the line, a 1 keeps it. Manchester: the first half
  // of a bit is its complement.
  function automatic line_for(input b, input prev, input nrzi, input m);
    line_for = nrzi ? (prev ^ !b) : (b ^ m);
  endfunction
  always @(posedge clk) begin
    if (!rst_n)
      out_r <= 1'b0;
    else if (start)
      out_r <= line_for(bit_start, out_r, nrzi_tx, manch);
    else if (burst_next)
      out_r <= line_for(first_data, out_r, nrzi_tx, manch);
    else if (!active_r || done || !run)
      out_r <= idle_next;
    else if (half_tick)
      out_r <= !out_r;
    else if (stuff_tx)
      out_r <= line_for(!cur_bit, out_r, nrzi_tx, manch);
    else if (tail_step)
      out_r <= line_for(bit_tail, out_r, nrzi_tx, manch);
    else if (advance)
      out_r <= line_for(frame_bit, out_r, nrzi_tx, manch);
    else if (!nrzi_tx && !manch && !stuffing && !tailing)
      out_r <= frame_bit;
  end

  // ---------------------------------------------------------- bit coder
  // One coded bit per event: a transmitted bit (new frame, next burst word,
  // advance, stuff or tail bit) or a received sample (stuff or not).
  wire fresh = start && !active_r;       // starting from idle: runs restart
  wire present_data = start || burst_next || advance;
  wire tx_evt = present_data || stuff_tx || tail_step;
  wire coded_evt = coder_rx ? sample_raw : tx_evt;
  wire stream_bit = coder_rx  ? in_bit :
                   start      ? bit_start :
                   burst_next ? first_data :
                   stuff_tx   ? !cur_bit :
                   tail_step  ? bit_tail : frame_bit;
  wire coded_stuff = stuff_tx || stuff_rx;
  // A frame bit: neither a stuff bit nor a tail bit.
  wire bit_taken = coder_rx ? sample_now : present_data;
  // Preserve the stuff/tail priority when a word boundary and a new start
  // share a clock. The CRC link sees only an accepted frame bit.
  // Whether the coded frame bit is a data bit: received, the sample's
  // index; sent, the index the bit is presented at (a new frame at 0, the
  // next burst word at its first data bit, an advance at index + 1).
  wire coded_data = coder_rx   ? in_data :
                    start      ? pre_n == 5'd0 :
                    burst_next ? 1'b1 :
                    next_index >= pre_n && next_index <= data_last;
  wire crc_frame_bit = (coder_rx ? sample_now && !ahead_end :
                        (present_data && !stuff_tx && !tail_step)) &&
                       (!link_data_only || coded_data);
  wire word_end = done || burst_next;
  // Late sampling is for plain full-duplex bytes. The input is already
  // synchronized in the I/O tile. Keep the TX cadence and capture the old
  // bit position one clock after each shift, even after the last TX bit.
  wire late_rx = step[12];
  reg late_valid, late_last, late_eop;
  reg [2:0] late_pos;
  reg [7:0] late_byte;
  wire [7:0] late_mask = 8'd1 << late_pos;
  wire [7:0] late_result = (late_byte & ~late_mask) | (in_line ? late_mask : 8'd0);
  wire late_complete = late_rx && late_valid && late_last && run;

  always @(posedge clk) begin
    if (!rst_n || !run || !late_rx) begin
      late_valid <= 1'b0;
      late_last  <= 1'b0;
      late_eop   <= 1'b0;
      late_pos   <= 3'd0;
      late_byte  <= 8'd0;
    end else begin
      late_valid <= shift_evt && !lead_wait;
      late_last  <= word_end;
      late_eop   <= done && burst_mode;
      if (shift_evt) late_pos <= data_pos[2:0];
      if (late_valid) late_byte <= late_result;
    end
  end

  assign word_pulse = bit_strobe ? bit_taken : word_end;
  wire [6:0] skip_base = fresh ? skip_n : skip_left;
  wire [2:0] run_b   = fresh ? 3'd0 : run_len;
  wire       armed_b = fresh ? !sof_arm : armed;
  wire [2:0] run_inc = run_b == 3'd7 ? 3'd7 : run_b + 3'd1;
  // A stuff position always restarts the run, as a correct stuff bit
  // would (a wrong one is flagged, and the stream stays in step).
  wire [2:0] run_update = (ones_run && (coded_stuff || !stream_bit)) ? 3'd0 :
                       ones_run ? run_inc :
                       (!coded_stuff && run_b != 3'd0 && stream_bit == cur_bit) ? run_inc : 3'd1;
  wire       arm_update = armed_b || !stream_bit;
  wire       stuff_bad = stuff_rx && (ones_run ? in_bit : in_bit == cur_bit);

  always @(posedge clk) begin
    if (!rst_n || !enable) begin
      run_len      <= 3'd0;
      cur_bit      <= 1'b0;
      armed        <= 1'b0;
      skip_left    <= 7'd0;
      mid          <= 1'b0;
      stuffing     <= 1'b0;
      tailing      <= 1'b0;
      tail_left    <= 6'd0;
      prev_in      <= 1'b0;
      stuff_err    <= 1'b0;
      first_half   <= 1'b0;
      manch_err    <= 1'b0;
      crc_absorb_r <= 1'b0;
      crc_bit_r    <= 1'b0;
      crc_emit_r   <= 1'b0;
    end else begin
      crc_absorb_r <= 1'b0;
      crc_emit_r   <= 1'b0;
      if (fresh) begin
        run_len   <= 3'd0;
        armed     <= !sof_arm;
        skip_left <= skip_n;
        stuff_err <= 1'b0;
        manch_err <= 1'b0;
        prev_in   <= idle_next;
      end
      if (coded_evt && run) begin
        run_len <= run_update;
        cur_bit <= stream_bit;
        armed   <= arm_update;
        if (stuff_bad)
          stuff_err <= 1'b1;
      end
      // crc_frame_bit implies coded_evt. Keeping this update separate from
      // the coder-state update avoids the tx/stuff/tail event OR on its path.
      if (crc_frame_bit && run && arm_update) begin
        // The first bit loads the configured count; later bits decrement the
        // live count. Share the decrementer across both cases.
        if (skip_base != 7'd0)
          skip_left <= skip_base - 7'd1;
        else begin
          crc_absorb_r <= 1'b1;
          crc_bit_r    <= stream_bit;
        end
      end
      if (sample_raw && nrzi_rx)
        prev_in <= in_line;
      if (half_rx)
        first_half <= in_line;
      if (manch_bad)
        manch_err <= 1'b1;
      if (half_tick || half_rx)
        mid <= 1'b1;
      else if (tx_evt || (manch_rx && sample_raw) || !active_r || done || !run)
        mid <= 1'b0;
      // Transmit phase: a stuff bit or the tail is on the line.
      if (tx_evt || !active_r || done || !run)
        stuffing <= stuff_tx;
      if (start || !active_r || done || !run)
        tailing <= 1'b0;
      else if (tail_step) begin
        tailing   <= 1'b1;
        tail_left <= (tailing ? tail_left : tail_n) - 6'd1;
        crc_emit_r <= 1'b1;
      end
    end
  end

  always @(posedge clk) begin
    if (!rst_n) begin
      tx_word <= 16'd0;
    end else if ((start || burst_next) && auto_pull) begin
      tx_word <= {8'd0, tx_data};
    end else if (cfg_we && cfg_addr == 3'd0 && !active_r) begin
      tx_word <= cfg_data;
    end
  end

  always @(posedge clk) begin
    if (!rst_n || !enable) begin
      rx_word      <= 16'd0;
      post_cap     <= 4'd0;
      par_cap      <= 1'b0;
      post_wrong   <= 1'b0;
      index        <= 5'd0;
      active_r     <= 1'b0;
      lead_wait    <= 1'b0;
      push_pending <= 1'b0;
      push_byte    <= 8'd0;
      push_eop     <= 1'b0;
      push_err     <= 1'b0;
      word_bad     <= 1'b0;
      last_word    <= 16'd0;
      overrun      <= 1'b0;
      burst_end_seen <= 1'b0;
      word_eop     <= 1'b0;
      word_err     <= 1'b0;
      ahead_valid  <= 1'b0;
      ahead_byte   <= 8'd0;
      ahead_err    <= 1'b0;
    end else begin
      if (rx_grant)
        push_pending <= 1'b0;
      // Whether or not it is pushed, each word records its error tag, so a
      // host that reads words itself sees a bad parity or post bit.
      if (late_complete) begin
        word_bad <= 1'b0;
        last_word <= {8'd0, late_result};
      end else if (word_end && !late_rx) begin
        word_bad <= done && (post_bad || par_bad || stuff_err || stuff_bad || manch_err || manch_bad);
        last_word <= rx_next;
      end
      // End lookahead: the held word goes out first (the next word's
      // first sample, or the end level); a word that ends with the burst
      // continuing is held instead of pushed. Words are at least two bits
      // (the compiler's rule), so a held word's push and the next word's
      // end never share a clock.
      if (late_complete && auto_push) begin
        if (push_pending && !rx_grant)
          overrun <= 1'b1;
        push_pending <= 1'b1;
        push_byte <= late_result;
        push_eop <= late_eop;
        push_err <= 1'b0;
      end else if (ahead_end || ahead_push) begin
        if (push_pending && !rx_grant)
          overrun <= 1'b1;
        push_pending <= 1'b1;
        push_byte    <= ahead_byte;
        push_eop     <= ahead_end;
        push_err     <= ahead_err || (ahead_end && io[13] && !crc_ok);
      end else if (word_end && !late_rx && auto_push && !(eop_ahead && burst_next)) begin
        if (push_pending && !rx_grant)
          overrun <= 1'b1;
        push_pending <= 1'b1;
        // Include a data bit captured on this same cycle.
        push_byte <= rx_next[7:0];
        push_eop  <= done && burst_mode;
        push_err  <= done && (post_bad || par_bad || stuff_err || stuff_bad || manch_err || manch_bad);
      end
      if (ahead_end || ahead_push || abort || (start && !active_r))
        ahead_valid <= 1'b0;
      if (word_end && auto_push && eop_ahead && burst_next) begin
        ahead_valid <= 1'b1;
        ahead_byte  <= rx_next[7:0];
        ahead_err   <= stuff_err || stuff_bad || manch_err || manch_bad;
      end

      if (start || burst_next) begin
        word_eop <= auto_pull && tx_eop;
        word_err <= auto_pull && tx_err;
      end
      if (start) begin
        active_r  <= 1'b1;
        index     <= 5'd0;
        lead_wait <= lead;
        rx_word   <= 16'd0;
        post_cap  <= 4'd0;
        par_cap   <= 1'b0;
        post_wrong <= 1'b0;
        burst_end_seen <= 1'b0;
      end else if (burst_next) begin
        index     <= pre_n;
        lead_wait <= lead;
        rx_word   <= 16'd0;
      end else if (active_r) begin
        if (levels[burst[4:0]])
          burst_end_seen <= 1'b1;
        rx_word <= rx_next;
        if (post_sample) begin
          post_cap <= {post_cap[2:0], in_bit};
          if (parity_slot)
            par_cap <= in_bit;
          else if (in_bit != post_val)
            post_wrong <= 1'b1;
        end
        if (shift_evt) begin
          if (lead_wait)
            lead_wait <= 1'b0;
          else if (!at_last)
            index <= index + 5'd1;
        end
        if (done || abort || ahead_end)
          active_r <= 1'b0;
      end
    end
  end
endmodule
`default_nettype wire

`default_nettype none
// =============================================================================
// crc_pe: the CRC cell. A bit-serial LFSR of width 1..32 with any
// polynomial, fed in wire order. It absorbs a data line, can shift out its
// complemented register MSB first (appending the FCS of USB, CAN, Ethernet
// and similar), and compares the register with a check residue.
//
// Registers (16-bit, written through the host parameter port):
//   0/1 polynomial [15:0] / [31:16]
//   2/3 check residue [15:0] / [31:16]
//   4   [5:0] absorb line  [10:6] data level (lines 32-63)
//   5   [5:0] emit line    [10:6] init pulse line (lines 0-31)
//   6   [4:0] width-1      [5] init to all ones
//       [6] linked: absorb, data and emit come from shifter [7]'s bit coder
//       over a direct registered link instead of fabric lines (the
//       gates still apply)
//       [8] additive: a checksum, not a CRC (below)
//       [9] additive two's complement: drop the carry at each word end
//           (else one's complement: the carry wraps into the next word)
//   7   [4:0] absorb gate level  [5] absorb gated
//       [10:6] emit gate level   [11] emit gated
//
// A gated absorb or emit acts only while its gate level (lines
// 32-63) is high, so a raw timer edge can step the register in the same
// cycle as the shifter it serves; gating the edge in a logic cell instead
// would cost that cell's register cycle.
// `ok` is registered (it reflects the register one cycle earlier) so the
// 32-bit compare never sits in front of a fabric line select.
// `tail_out` predicts the CRC output after the current edge's update for a
// linked shifter tail. The fabric `out` keeps its current-state timing.
//
// Additive mode ([8]) sums words of `width` bits, fed LSB first in wire
// order (UART byte order), with a bit-serial adder: each absorbed bit adds
// into the register's bit 0 with the carry, and the register rotates right,
// so after `width` bits it holds the sum, aligned. One's complement keeps
// the carry across words (end-around carry: LIN's checksum, the Internet
// checksum); two's complement drops it at each word end (a modular sum, the
// Modbus LRC before negation). `value` and the check compare use the folded
// sum (the pending carry added back), valid at word boundaries. Emit shifts
// the folded sum out LSB first, complemented (`out` is its next bit): LIN
// and the Internet checksum send the inverted sum. The polynomial is not
// used.
//
// Priority per cycle: init, absorb, emit. While the fabric is disarmed the
// register holds its init value, so a frame needs no explicit init pulse.
// =============================================================================
module crc_pe (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        enable,
    input  wire        cfg_we,
    input  wire [2:0]  cfg_addr,
    input  wire [15:0] cfg_data,
    input  wire [63:0] lines,
    input  wire [1:0]  link_absorb,   // shifter k's CRC link
    input  wire [1:0]  link_bit,
    input  wire [1:0]  link_emit,
    output wire        out,
    output wire        tail_out,  // bit after this cycle's pending CRC update
    output wire        ok,
    output wire [31:0] value
);
  reg [31:0] poly;
  reg [31:0] check;
  reg [10:0] absorb_cfg;
  reg [10:0] emit_cfg;
  reg [9:0]  shape;
  reg        carry;           // additive: carry into the next bit
  reg [4:0]  bit_pos;         // additive: bit position within the word
  reg [11:0] gate_cfg;
  reg [31:0] crc;
  reg        ok_r;
  reg        out_r;

  // The width mask and top-bit select depend only on the shape register, so
  // they are registered alongside it rather than decoded every cycle.
  wire        shape_we   = cfg_we && cfg_addr == 3'd6;
  wire [4:0]  width_next = shape_we ? cfg_data[4:0] : shape[4:0];
  reg  [31:0] mask;
  reg  [31:0] top;
  always @(posedge clk) begin
    if (!rst_n) begin
      mask <= 32'd1;
      top  <= 32'd1;
    end else begin
      mask <= 32'hffffffff >> (5'd31 - width_next);
      top  <= 32'd1 << width_next;
    end
  end
  // ---- inputs
  wire        additive   = shape[8];
  wire        twos       = shape[9];
  wire        linked     = shape[6];
  wire        data_in    = linked ? link_bit[shape[7]]    : lines[{1'b1, absorb_cfg[10:6]}];
  wire        absorb_src = linked ? link_absorb[shape[7]] : lines[absorb_cfg[5:0]];
  wire        emit_src   = linked ? link_emit[shape[7]]   : lines[emit_cfg[5:0]];
  wire        absorb_now = absorb_src && (!gate_cfg[5]  || lines[{1'b1, gate_cfg[4:0]}]);
  wire        emit_now   = emit_src   && (!gate_cfg[11] || lines[{1'b1, gate_cfg[10:6]}]);

  // ---- CRC datapath
  wire        msb      = |(crc & top);
  wire        feedback = msb ^ data_in;
  wire [31:0] shifted  = crc << 1;
  // The shifter's link events are registered. At a one-clock bit period it
  // needs the CRC bit after the update at this edge: the final frame absorb
  // or the previous tail emit. Only the selected top bit is predicted, so
  // the shifter does not need a second 32-bit CRC datapath.
  wire shifted_msb = |(shifted & top);
  wire poly_msb    = |(poly & top);
  wire        next_msb    = !rst_n                                     ? 1'b0 :
                            (!enable || lines[{1'b0, emit_cfg[10:6]}]) ? shape[5] :
                            absorb_now                                 ? shifted_msb ^ (feedback && poly_msb) :
                            emit_now                                   ? shifted_msb :
                                                                         msb;

  // ---- additive datapath
  // One's complement fold: the pending carry added back. It never carries
  // again: a word sum r + w + c is at most 2*(2^n - 1) + 1, so it leaves
  // r all ones with a carry only if r was all ones with a carry before,
  // which init (carry 0) never starts.
  function automatic [31:0] fold(input [31:0] r, input c, input [31:0] m);
    fold = c ? ((r + 32'd1) & m) : r;
  endfunction
  wire        sum_bit   = crc[0] ^ data_in ^ carry;
  wire        sum_carry = (crc[0] & data_in) | (crc[0] & carry) | (data_in & carry);
  wire        word_last = bit_pos == shape[4:0];
  wire [31:0] add_crc   = ((crc >> 1) | (sum_bit ? top : 32'd0)) & mask;
  wire        add_carry = sum_carry && !(twos && word_last);
  wire [31:0] folded    = fold(crc, carry, mask);
  wire [31:0] emit_crc  = folded >> 1;
  wire        init_now  = !enable || lines[{1'b0, emit_cfg[10:6]}];
  wire [31:0] add_next  = init_now   ? (shape[5] ? mask : 32'd0) :
                          absorb_now ? add_crc :
                          emit_now   ? emit_crc :
                                       crc;
  wire        carry_next = init_now   ? 1'b0 :
                           absorb_now ? add_carry :
                           emit_now   ? 1'b0 :
                                        carry;
  // Bit 0 of the next folded sum, for a linked tail (one bit, not a
  // second 32-bit fold).
  wire        folded_next0 = add_next[0] ^ carry_next;

  // ---- next state (the registers below load exactly these)
  wire [31:0] crc_d   = additive   ? add_next :
                        init_now   ? (shape[5] ? mask : 32'd0) :
                        absorb_now ? (shifted ^ (feedback ? poly : 32'd0)) & mask :
                        emit_now   ? shifted & mask :
                                     crc;
  wire        carry_d = additive && carry_next;
  // ... and the mode and top bit after a shape write at this edge
  wire        additive_d = shape_we ? cfg_data[8] : additive;
  wire [31:0] top_d      = 32'd1 << width_next;

  // ---- outputs
  // `out` is registered: out_r loads what `additive ? !folded[0] : !msb`
  // will be after this edge (folded[0] = crc[0] ^ carry: mask[0] is always
  // set), so it equals that combinational function of the state on every
  // cycle, while the local it drives starts at a flop instead of the CRC
  // state and mode registers (the slow-corner setup paths through
  // cells[6] local 1, 55caa67).
  assign out      = out_r;
  assign tail_out = !linked  ? out :
                    additive ? !folded_next0 : !next_msb;
  assign ok       = ok_r;
  assign value = additive ? folded : crc;

  always @(posedge clk) begin
    if (!rst_n) begin
      poly       <= 32'd0;
      check      <= 32'd0;
      absorb_cfg <= 11'd0;
      emit_cfg   <= 11'd0;
      shape      <= 10'd0;
      gate_cfg   <= 12'd0;
    end else if (cfg_we) begin
      case (cfg_addr)
        3'd0:    poly[15:0]   <= cfg_data;
        3'd1:    poly[31:16]  <= cfg_data;
        3'd2:    check[15:0]  <= cfg_data;
        3'd3:    check[31:16] <= cfg_data;
        3'd4:    absorb_cfg   <= cfg_data[10:0];
        3'd5:    emit_cfg     <= cfg_data[10:0];
        3'd6:    shape        <= cfg_data[9:0];
        default: gate_cfg     <= cfg_data[11:0];   // 3'd7
      endcase
    end
  end

  always @(posedge clk) begin
    if (!rst_n)
      ok_r <= 1'b0;
    else
      ok_r <= (((additive ? folded : crc) ^ check) & mask) == 32'd0;
  end

  always @(posedge clk)
    if (!rst_n) out_r <= 1'b1;                  // crc 0, not additive: !msb
    else        out_r <= additive_d ? !(crc_d[0] ^ carry_d) : !(|(crc_d & top_d));

  always @(posedge clk) begin
    if (!rst_n) begin
      crc     <= 32'd0;
      carry   <= 1'b0;
      bit_pos <= 5'd0;
    end else if (additive) begin
      crc   <= crc_d;
      carry <= carry_d;
      if (init_now)
        bit_pos <= 5'd0;
      else if (absorb_now)
        bit_pos <= word_last ? 5'd0 : bit_pos + 5'd1;
    end else begin
      carry   <= carry_d;                     // 0
      bit_pos <= 5'd0;
      crc     <= crc_d;
    end
  end
endmodule
`default_nettype wire

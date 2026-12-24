`default_nettype none
// =============================================================================
// tile_shifter: a shifter cell as one self-contained block (HARD_MACROS.md).
//
// Sinks: 0 start, 1 shift, 2 abort, 3 sample, 4 in (level), 5 burst end
// (level). Locals: word, stop (both registered here), out, active. The
// shifter's registers 1-6 come over the parameter port; register 7 is a
// byte the host loads for a host-fed stream.
//
// Byte sources and sinks:
//   - TX: the word network when this is its tx cell (is_tx), else the
//     held byte. The grant is the source's readiness: the shifter reads it
//     only while it requests, so the request never loops back into its own
//     start decision.
//   - RX: the word network when this is its rx cell (is_rx), else the
//     host's one-byte receive register (rx_full, rx_over, rx_hold).
//   - CRC link to the CRC cell beside it (crc_tail, crc_ok in; absorb, bit,
//     emit out), selected by the mesh.
// =============================================================================
module tile_shifter #(parameter BYTE_ONLY = 0) (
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
  input  wire        is_rx,
  input  wire        wn_tx_valid,
  input  wire [8:0]  wn_tx,          // {eop, byte}
  input  wire        wn_rx_ready,
  output wire        tx_req,
  output wire        rx_req,
  output wire [7:0]  rx_byte,
  output wire        rx_eop,
  output wire        rx_err,
  // host
  output wire        held_full,
  output wire        host_valid,
  input  wire        rx_pop,
  output reg         rx_full,
  output reg         rx_over,
  output reg  [7:0]  rx_hold,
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

  // Fabric lines: 1 start, 2 shift, 3 abort, 4 sample; levels 33 in,
  // 34 burst end.
  wire [63:0] lines = {29'b0, s[5], s[4], 1'b0, 27'b0, s[2], s[3], s[1], s[0], 1'b0};

  // Register 7: the host-fed byte, taken at the shifter's next request.
  reg [7:0] held;
  reg       full;
  always @(posedge clk)
    if (!rst_n || !run) full <= 1'b0;
    else if (loaded && param_here && param_addr == 3'd7) begin
      held <= param_data[7:0];
      full <= 1'b1;
    end else if (!is_tx && tx_req && full) full <= 1'b0;
  assign held_full = full;

  wire tx_grant = is_tx ? wn_tx_valid : full;
  wire rx_grant = is_rx ? rx_req && wn_rx_ready : rx_req;

  wire        word, stop, out, active, pulls;
  wire [15:0] rx_data, status;
  shifter_pe #(.TILE_LINES(1), .BYTE_ONLY(BYTE_ONLY)) core(
    .clk(clk), .rst_n(rst_n), .enable(run),
    .cfg_we(loaded && param_here), .cfg_addr(param_addr), .cfg_data(param_data),
    .cfg_bank(2'b11), .ctx_next(1'b0),
    .lines(lines), .out(out), .active(active), .word_pulse(word), .stop_pulse(stop),
    .rx_data(rx_data), .status(status),
    .pulls(pulls), .tx_request(tx_req), .tx_grant(tx_grant),
    .tx_data(is_tx ? wn_tx[7:0] : held), .tx_eop(is_tx && wn_tx[8]), .tx_err(1'b0),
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
  assign locals = {active, out, pulse_q};

  // Two-byte host receive queue. The public host interface still reads one
  // byte at a time through rx_hold/rx_pop; the second entry absorbs one host
  // service gap without coupling the shifter to the protocol or SRAM ports.
  assign host_valid = !is_rx && rx_req;
  reg [7:0] rx_q0, rx_q1;
  reg [1:0] rx_count;
  reg       rx_rd_ptr;
  // A two-entry circular queue advances the write pointer by count modulo two.
  wire      rx_wr_ptr = rx_rd_ptr ^ rx_count[0];
  wire      rx_pop_valid = rx_pop && (|rx_count);
  wire      rx_enqueue = host_valid && ((!rx_count[1]) || rx_pop_valid);
  always @* begin
    rx_full = |rx_count;
    rx_hold = rx_rd_ptr ? rx_q1 : rx_q0;
  end
  always @(posedge clk)
    if (!rst_n || !run) begin
      rx_count <= 0;
      rx_rd_ptr <= 0;
      rx_over <= 1'b0;
    end else begin
      if (host_valid && !rx_enqueue) rx_over <= 1'b1;
      if (rx_enqueue) begin
        if (rx_wr_ptr) rx_q1 <= rx_byte;
        else           rx_q0 <= rx_byte;
      end
      if (rx_pop_valid) rx_rd_ptr <= ~rx_rd_ptr;
      // Only 0->1 or 1->2 on enqueue and 2->1 or 1->0 on pop.
      case ({rx_enqueue, rx_pop_valid})
        2'b10: rx_count <= {rx_count[0], !rx_count[0]};
        2'b01: rx_count <= {1'b0, rx_count[1]};
        default: ;
      endcase
    end

  always @(posedge clk)
    if (!run || seen_clear) seen <= 4'd0;
    else                    seen <= seen | locals;
endmodule
`default_nettype wire

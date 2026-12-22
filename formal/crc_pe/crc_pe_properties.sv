`default_nettype none

// CRC tile (32-bit configuration) against the mirror-image formulation used
// by software: a right-shifting register with the bit-reversed polynomial.
// The two agree on every absorb, emit (each optionally gated by a level),
// init, output bit and residue match
// (the match one cycle late, since `ok` is registered), whether absorb,
// data and emit come from signal-space lines or a shifter's CRC link.
module crc_pe_properties (input wire clk);   // one solver step = one clock cycle
  reg [1:0] reset_cycles = 2'b0;
  wire rst_n = reset_cycles >= 2;

  (* anyseq *) reg        enable;
  (* anyseq *) reg        cfg_we;
  (* anyseq *) reg [2:0]  cfg_addr;
  (* anyseq *) reg [15:0] cfg_data;
  (* anyseq *) reg [63:0] lines_any;
  (* anyseq *) reg [1:0]  link_absorb, link_bit, link_emit;
  wire [63:0] lines = {lines_any[63:2], 1'b1, 1'b0};
  wire out, tail_out, ok;
  wire [31:0] value;

  crc_pe dut (
      .clk(clk), .rst_n(rst_n), .enable(enable),
      .cfg_we(cfg_we), .cfg_addr(cfg_addr), .cfg_data(cfg_data),
      .lines(lines), .link_absorb(link_absorb), .link_bit(link_bit),
      .link_emit(link_emit), .out(out), .tail_out(tail_out),
      .ok(ok), .value(value)
  );

  function automatic [31:0] reverse(input [31:0] v);
    integer i;
    for (i = 0; i < 32; i = i + 1) reverse[i] = v[31 - i];
  endfunction

  reg [31:0] poly_s = 32'd0, check_s = 32'd0;
  reg [10:0] absorb_s = 11'd0, emit_s = 11'd0;
  reg        serial_s = 0;
  reg        ones_s = 1'b0;
  reg        linked_s = 1'b0, link_k_s = 1'b0;
  reg [11:0] gate_s = 12'd0;
  reg [31:0] r = 32'd0;      // reflected register
  reg        configured = 1'b0;

  // Width fixed at 32 bits: the shape register is only ever written as such.
  always @(*) if (rst_n && cfg_we && cfg_addr == 3'd6) assume(cfg_data[4:0] == 5'd31);
  // Polynomial mode (additive mode has its own model, crc_pe_additive_properties).
  always @(*) if (rst_n && cfg_we && cfg_addr == 3'd6) assume(cfg_data[9:8] == 2'd0);
  always @(*) if (rst_n && cfg_we) assume(!enable);

  wire absorb_m = linked_s ? link_absorb[link_k_s] : lines[absorb_s[5:0]];
  wire data_m   = linked_s ? link_bit[link_k_s] : lines[{1'b1, absorb_s[10:6]}];
  wire emit_m   = linked_s ? link_emit[link_k_s] : lines[emit_s[5:0]];
  wire init_m   = !enable || lines[{1'b0, emit_s[10:6]}];
  wire take_m   = absorb_m && (!gate_s[5] || lines[{1'b1, gate_s[4:0]}]);
  wire step_m   = emit_m && (!gate_s[11] || lines[{1'b1, gate_s[10:6]}]);
  wire [31:0] r_after = init_m ? (ones_s ? 32'hffffffff : 32'd0) :
                        take_m ? ((r >> 1) ^ (((r[0] && !serial_s) ^ data_m) ? reverse(poly_s) : 32'd0)) :
                        step_m ? (r >> 1) : r;

  always @(posedge clk) begin
    if (reset_cycles != 2'd3)
      reset_cycles <= reset_cycles + 1'b1;
    if (!rst_n) begin
      poly_s <= 32'd0; check_s <= 32'd0; absorb_s <= 11'd0; emit_s <= 11'd0;
      serial_s <= 0; ones_s <= 1'b0; gate_s <= 12'd0; r <= 32'd0; configured <= 1'b0;
      linked_s <= 1'b0; link_k_s <= 1'b0;
    end else begin
      if (cfg_we) begin
        case (cfg_addr)
          3'd0: poly_s[15:0] <= cfg_data;
          3'd1: poly_s[31:16] <= cfg_data;
          3'd2: check_s[15:0] <= cfg_data;
          3'd3: check_s[31:16] <= cfg_data;
          3'd4: absorb_s <= cfg_data[10:0];
          3'd5: emit_s <= cfg_data[10:0];
          3'd6: begin
            serial_s <= cfg_data[11]; ones_s <= cfg_data[5]; linked_s <= cfg_data[6]; link_k_s <= cfg_data[7];
            configured <= 1'b1;
          end
          3'd7: gate_s <= cfg_data[11:0];
        endcase
      end
      r <= r_after;
    end
  end

  reg past_valid = 1'b0;
  reg past_match = 1'b0;
  always @(posedge clk) begin
    past_valid <= rst_n && configured;
    past_match <= r == reverse(check_s);
  end

  always @(*) begin
    if (rst_n && past_valid) begin
      assert(value == reverse(r));
      assert(out == !r[0]);
      assert(tail_out == (linked_s ? !r_after[0] : !r[0]));
      assert(ok == past_match);     // registered compare
      cover(ok && enable && poly_s == 32'h04c11db7);
    end
  end
endmodule

`default_nettype wire

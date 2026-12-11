`default_nettype none

// Formal contract for the mesh's registered word router. The environment
// models the real static-per-run configuration and ready/valid sources.
// Properties check configuration legality independently and endpoint beat
// stability under backpressure.
module word_network_properties #(parameter SLIM = 0)(input wire clk);
  reg [1:0] reset_cycles = 0;
  wire rst_n = reset_cycles >= 2;
  always @(posedge clk) if (reset_cycles != 3) reset_cycles <= reset_cycles + 1'b1;

  (* anyseq *) reg [31:0] sel;
  (* anyseq *) reg [7:0] esc_match0, esc_match1, esc_byte, esc_repl0, esc_repl1;
  (* anyseq *) reg [15:0] cmp_value, cmp_mask;
  (* anyseq *) reg cmp_dynamic, cmp_capture, split_msb_first, gate_open;
  (* anyseq *) reg [3:0] tap_sel;
  (* anyseq *) reg [15:0] rd_data, rx_data, st_data, cap_data;
  (* anyseq *) reg rd_valid, rx_valid, st_valid, cap_valid, wr_ready, tx_ready;

  wire valid_config, cmp_match, tap_match, tap_mismatch;
  wire rd_ready, rx_ready, st_ready, cap_ready, wr_valid, tx_valid;
  wire [15:0] wr_data, tx_data;
  word_network #(.SLIM(SLIM)) dut (
    .clk(clk), .rst_n(rst_n), .sel(sel), .valid_config(valid_config),
    .esc_match0(esc_match0), .esc_match1(esc_match1), .esc_byte(esc_byte),
    .esc_repl0(esc_repl0), .esc_repl1(esc_repl1), .cmp_value(cmp_value),
    .cmp_mask(cmp_mask), .cmp_dynamic(cmp_dynamic), .cmp_capture(cmp_capture),
    .split_msb_first(split_msb_first), .gate_open(gate_open), .cmp_match(cmp_match),
    .tap_sel(tap_sel), .tap_match(tap_match), .tap_mismatch(tap_mismatch),
    .rd_data(rd_data), .rd_valid(rd_valid), .rd_ready(rd_ready),
    .rx_data(rx_data), .rx_valid(rx_valid), .rx_ready(rx_ready),
    .st_data(st_data), .st_valid(st_valid), .st_ready(st_ready),
    .cap_data(cap_data), .cap_valid(cap_valid), .cap_ready(cap_ready),
    .wr_data(wr_data), .wr_valid(wr_valid), .wr_ready(wr_ready),
    .tx_data(tx_data), .tx_valid(tx_valid), .tx_ready(tx_ready)
  );

  // Reachability contract, independently stated as source masks by sink.
  function automatic allowed(input integer sink, input integer source);
    reg [9:0] mask;
    begin
      case (sink)
        0: mask = 10'b1111010100;
        1: mask = 10'b0001100010;
        2: mask = 10'b0000000010;
        3: mask = 10'b0000100110;
        4: mask = 10'b0001000100;
        5: mask = 10'b0000010100;
        6: mask = 10'b0011000100;
        7: mask = 10'b0000001000;
        default: mask = 10'b0;
      endcase
      if (SLIM) begin
        case (sink)
          0: mask = 10'b0010000100; // RX or gate
          1: mask = 10'b0000000010; // reader
          4: mask = 10'b0000000100; // RX
          default: mask = 10'b0;
        endcase
      end
      allowed = source < 10 && mask[source];
    end
  endfunction

  reg ref_valid;
  integer i, j;
  always @* begin
    ref_valid = 1'b1;
    for (i = 0; i < 8; i = i + 1) begin
      if (sel[4*i +: 4] >= 10) ref_valid = 1'b0;
      else if (sel[4*i +: 4] != 0 && !allowed(i, sel[4*i +: 4])) ref_valid = 1'b0;
      for (j = i + 1; j < 8; j = j + 1)
        if (sel[4*i +: 4] != 0 && sel[4*i +: 4] == sel[4*j +: 4]) ref_valid = 1'b0;
    end
  end

  // The mesh loads this configuration before run and keeps it static while
  // processing words. Inputs honor ordinary ready/valid source semantics.
  always @(posedge clk) begin
    if (rst_n) begin
      assume($stable(sel));
      assume($stable({esc_match0, esc_match1, esc_byte, esc_repl0, esc_repl1,
                      cmp_value, cmp_mask, cmp_dynamic, split_msb_first, tap_sel}));
      if ($past(rst_n && rd_valid && !rd_ready)) assume(rd_valid && $stable(rd_data));
      if ($past(rst_n && rx_valid && !rx_ready)) assume(rx_valid && $stable(rx_data));
      if ($past(rst_n && st_valid && !st_ready)) assume(st_valid && $stable(st_data));
      if ($past(rst_n && cap_valid && !cap_ready)) assume(cap_valid && $stable(cap_data));

      assert(valid_config == ref_valid);
      if ($past(rst_n && wr_valid && !wr_ready)) assert(wr_valid && $stable(wr_data));
      if ($past(rst_n && tx_valid && !tx_ready)) assert(tx_valid && $stable(tx_data));
      cover(valid_config && wr_valid && wr_ready);
      cover(valid_config && tx_valid && tx_ready);
    end
  end
endmodule

`default_nettype wire

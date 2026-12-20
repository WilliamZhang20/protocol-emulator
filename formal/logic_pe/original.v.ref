`default_nettype none
// =============================================================================
// logic_pe: the logic PE.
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
module logic_pe (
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

`ifdef LUT_CASCADE
  // Eight LUT4/FF pairs. In wide mode q4 selects the high cofactor
  // (LUT6 or LUT7) for D4 and D5. No combinational feedback.
  // Bit 343 selects wide operation. Bits 0..239 hold eight 30-bit words.
  wire [19:0] pool = {in[7:6], h, q, in[5:0]};
  wire [3:0] b0 = {pool[18], pool[17], pool[10], pool[1]};
  wire [3:0] b1 = {pool[11], pool[9], pool[4], pool[2]};
  wire [7:0] b2 = {pool[14], pool[13], pool[11], pool[8], pool[7], pool[6], pool[5], pool[3]};
  wire [7:0] b3 = {pool[19], pool[16], pool[15], pool[14], pool[12], pool[10], pool[7], pool[0]};
  wire [7:0] enables = {1'b0, in[5:0], 1'b1};
  wire [7:0] result;
  wire wide = cfg[343];
  genvar k;
  generate for (k = 0; k < 8; k = k + 1) begin: lut
    wire [29:0] f = cfg[30*k +: 30];
    wire [15:0] truth = f[15:0];
    wire [3:0] idx = {b3[f[25:23]], b2[f[22:20]], b1[f[19:18]], b0[f[17:16]]};
    assign result[k] = truth[idx];
    wire d;
    if (k == 4 || k == 5) begin: cascade
      assign d = wide && q[4] ? result[k+2] : result[k];
    end else begin: single
      assign d = result[k];
    end
    // Wide outputs continue sampling when stopped. State resets to zero.
    always @(posedge clk)
      if (wide && k < 4) q[k] <= rst_n && d;
      else if (!rst_n || !run) q[k] <= f[29];
      else if (enables[f[28:26]]) q[k] <= d;
  end endgenerate
  assign loc = q[3:0];
`else
  // COMPACT_LOGIC packs four distinct 15-source banks plus zero.
  // Pin i omits sources 3i..3i+2. The compiler permutes LUT arguments
  // and truth bits together (experiments/switch_grid/compact_logic).
  // LUT k uses 36 bits: truth, four 4-bit selects, enable, initial q.
`ifdef COMPACT_LOGIC
  wire [17:0] pool = {h, q, in[5:0]};
  wire [15:0] bank0 = {1'b0, pool[17:3]};
  wire [15:0] bank1 = {1'b0, pool[17:6], pool[2:0]};
  wire [15:0] bank2 = {1'b0, pool[17:9], pool[5:0]};
  wire [15:0] bank3 = {1'b0, pool[17:12], pool[8:0]};
  wire [7:0] enables = {1'b0, in[5:0], 1'b1};
  genvar k;
  generate for (k = 0; k < 8; k = k + 1) begin: lut
    wire [35:0] f = cfg[36*k +: 36];
    wire [15:0] truth = f[15:0];
    wire [3:0] idx = {bank3[f[31:28]], bank2[f[27:24]], bank1[f[23:20]], bank0[f[19:16]]};
    always @(posedge clk)
      if (!rst_n || !run)         q[k] <= f[35];
      else if (enables[f[34:32]]) q[k] <= truth[idx];
  end endgenerate
`else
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
`endif

  // Control actor.
  reg  [1:0]  state;
  wire [11:0] state_rows [0:3];               // per state: its two rows
  wire [15:0] state_outs [0:3];               // per state: its four output selects
  genvar s;
  generate for (s = 0; s < 4; s = s + 1) begin: per_state
    assign state_rows[s] = cfg[12*s +: 12];
    assign state_outs[s] = cfg[48 + 16*s +: 16];
  end endgenerate
  wire [11:0] rows   = state_rows[state];
  wire [9:0]  pick   = {in, 1'b1, 1'b0};     // 0 zero, 1 one, 2-9 input 0-7
  wire [8:0]  events = {in, 1'b0};           // 0 none, 1-8 input 0-7
  wire hit0 = rows[3:0] < 4'd9 && events[rows[3:0]];
  wire hit1 = rows[9:6] < 4'd9 && events[rows[9:6]];
  always @(posedge clk)
    if (!rst_n || !run || !cfg[343]) state <= 2'd0;
    else if (hit0)                   state <= rows[5:4];
    else if (hit1)                   state <= rows[11:10];

  wire [15:0] selects = state_outs[state];
  reg  [3:0]  actor_out;
  integer j;
  always @(posedge clk)
    for (j = 0; j < 4; j = j + 1)
      actor_out[j] <= rst_n && selects[4*j +: 4] < 4'd10 && pick[selects[4*j +: 4]];

  assign loc = cfg[343] ? actor_out : q[3:0];
`endif
endmodule
`default_nettype wire

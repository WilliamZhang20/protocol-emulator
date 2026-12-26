// Common combinational selectors. Inputs 0 and 1 are constants.
module pad_pick #(parameter LOW=3, parameter [63:0] MASK=~64'd0)(
    input wire [63:0] pool, input wire [5:0] sel, output wire bit_out);
  localparam W = 1 << LOW;
  wire [63:0] available = pool & MASK;
  reg [W-1:0] lane;
  integer bank;
  always @* begin
    lane = 0;
    for (bank=0; bank<64/W; bank=bank+1)
      lane = lane | ({W{sel[5:LOW] == bank[5-LOW:0]}} & available[bank*W+:W]);
  end
  assign bit_out = lane[sel[LOW-1:0]];
endmodule

// Each of six channels stores one global selector plus two three-bit
// indices into {six shared signals, high, low}.
module pad_pool #(parameter [383:0] MASK=~384'd0)(
    input wire [63:0] pool, input wire [71:0] cfg, output wire [11:0] result);
  wire [7:0] signals;
  assign signals[1:0] = 2'b10;
  for (genvar i=0;i<6;i=i+1) begin: lane
    pad_pick #(.MASK(MASK[64*i+:64])) pick(pool,cfg[12*i+:6],signals[i+2]);
    assign result[2*i]   = signals[cfg[12*i+6+:3]];
    assign result[2*i+1] = signals[cfg[12*i+9+:3]];
  end
endmodule

// Maintain the original value paths. Two channels share one dynamic
// enable. Constants are local. Distinct simultaneous enables in a pair
// fail closed. The image checker rejects such a configuration.
module pad_pairs(input wire [63:0] pool, input wire [71:0] cfg,
                 input wire [5:0] used, output wire [11:0] result);
  for (genvar i=0;i<6;i=i+1) begin: value
    pad_pick pick(pool,cfg[12*i+:6],result[2*i]);
  end
  for (genvar p=0;p<3;p=p+1) begin: pair
    localparam A = p==0 ? 0 : p==1 ? 2 : 3;
    localparam B = p==0 ? 1 : p==1 ? 5 : 4;
    wire [5:0] a = cfg[12*A+6+:6], b = cfg[12*B+6+:6];
    wire da = used[A] && |a[5:1], db = used[B] && |b[5:1];
    wire conflict = da && db && a != b;
    wire enable;
    pad_pick pick(pool,da ? a : b,enable);
    assign result[2*A+1] = da ? enable && !conflict : a[0];
    assign result[2*B+1] = db ? enable && !conflict : b[0];
  end
endmodule

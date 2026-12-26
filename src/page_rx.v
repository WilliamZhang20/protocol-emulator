`default_nettype none
// Secondary SRAM page writer. One aligned page per stream. Sinks use
// committed, not reserved, counts. Full pages do not block other sources.
// One registered request keeps address and data stable across bank stalls.
module page_rx #(parameter N=2, parameter W=8) (
  input wire clk, run,
  input wire [N-1:0] request, input wire [8*N-1:0] bytes,
  output wire [N-1:0] grant, output reg [N*(W+1)-1:0] counts,
  output reg valid, input wire ready, output reg [7:0] data,
  output reg [8:0] offset
);
  reg [N-1:0] upper, owner;
  wire [N-1:0] eligible;
  wire commit = ready && valid;
  for (genvar i=0; i<N; i=i+1) begin
    wire [W:0] used = counts[(W+1)*i+:W+1];
    // Do not reserve past the end or issue the same address twice.
    assign eligible[i] = request[i] && !used[W] && !(valid && owner[i]);
  end
  wire [N-1:0] high = eligible & upper;
  wire [N-1:0] choices = |high ? high : eligible;
  assign grant = run && (!valid || ready) ? choices & -choices : 0;
  always @(posedge clk) begin
    if (!run) begin
      upper <= 0;
      valid <= 0;
      owner <= 0;
      counts <= 0;
    end else begin
      if (!valid || ready) begin
        valid <= |grant;
        owner <= grant;
      end
      for (integer i=0; i<N; i=i+1) begin
        if (commit && owner[i]) counts[(W+1)*i+:W+1] <= counts[(W+1)*i+:W+1] + 1'b1;
        if (grant[i]) begin
          offset <= {i[8-W:0],counts[(W+1)*i+:W]};
          data <= bytes[8*i+:8];
          upper <= {N{1'b1}} << (i+1);
        end
      end
    end
  end
endmodule

`default_nettype wire

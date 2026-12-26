// Multiplex byte streams into an append-only DMA region. Each record is
// {status + source, data}. Keep one record stable through arbitrary stalls.
// The producer keeps its request asserted until grant. Size the DMA region
// to an even number of bytes and drain before stopping the fabric.
module shared_rx #(parameter N=5) (
  input wire clk, run,
  input wire [N-1:0] request, eop, error,
  input wire [8*N-1:0] bytes,
  output wire [N-1:0] grant,
  output reg valid, input wire ready, output wire [7:0] data
);
  reg [N-1:0] upper;
  reg payload;
  reg [7:0] tag, value;
  wire [N-1:0] high = request & upper;
  wire [N-1:0] candidates = |high ? high : request;
  wire [N-1:0] winner = candidates & -candidates;
  wire advance = !valid || (ready && payload);
  assign grant = run && advance ? winner : 0;
  assign data = payload ? value : tag;

  always @(posedge clk) begin
    if (!run) begin
      valid <= 0;
      payload <= 0;
      upper <= 0;
    end else if (advance) begin
      valid <= |winner;
      payload <= 0;
      for (integer i=0; i<N; i=i+1) begin
        if (winner[i]) begin
          tag <= {error[i],eop[i],2'b00,i[3:0]};
          value <= bytes[8*i+:8];
          upper <= {N{1'b1}} << (i+1);
        end
      end
    end else if (ready) payload <= 1;
  end
endmodule

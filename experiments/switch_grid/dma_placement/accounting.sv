// Inductive step for a two-entry ring and the packet endpoint calculation.
// A start clears packet counters even when an active writer keeps its queue.
// The reset base case is the all-zero state.
module accounting(
    input wire rd, wr, push, pop, start,
    input wire [1:0] queued, initial_count,
    input wire [10:0] written, accepted
);
  wire [1:0] next_q = queued + {1'b0, push} - {1'b0, pop};
  wire next_rd = rd ^ pop;
  wire next_wr = wr ^ push;
  wire [1:0] next_initial = start ? next_q : initial_count;
  wire [10:0] next_written = start ? 0 : written + pop;
  wire [10:0] next_accepted = start ? 0 : accepted + push;
  wire [2:0] delta = {1'b0, queued} + 3'd1 - {1'b0, initial_count};
  wire [10:0] packet_end = written + {{8{delta[2]}}, delta};
  always @* begin
    assume(queued <= 2 && initial_count <= 2);
    assume(!push || queued < 2 || pop);
    assume(!pop || queued > 0);
    assume(wr == (rd ^ queued[0]));
    assume(accepted == 11'(written + queued - initial_count));
    assert(next_q <= 2);
    assert(next_wr == (next_rd ^ next_q[0]));
    assert(next_accepted == 11'(next_written + next_q - next_initial));
    assert(packet_end == accepted + 11'd1);
  end
endmodule

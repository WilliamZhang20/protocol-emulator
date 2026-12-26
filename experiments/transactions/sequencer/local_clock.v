// One countdown for periodic enables, serial pacing, and event counting.
// The mapper computes the two phase reloads and the decision boundary.
module local_clock(
  input wire clk, rst_n, run, start, stop, aux,
  input wire [15:0] first, period,
  input wire [2:0] mode,
  input wire [7:0] near_phase, far_phase, boundary,
  input wire limit_we,
  input wire [15:0] limit_data,
  output reg tick, level, rise, fall
`ifdef FORMAL
  , output wire [15:0] f_count, output wire f_last
`endif
);
  reg [15:0] remaining;
  reg last;
`ifdef FORMAL
  assign f_count = remaining;
  assign f_last = last;
`endif
  wire [15:0] decrement = remaining - 1'b1;
  wire [1:0] action = mode[1:0];
  wire step = !stop && (action != 0 ? action != 1 || aux : !aux);
  wire expire = step && remaining == 1;
  wire [7:0] phase_reload = remaining[7:0] > boundary ? far_phase : near_phase;
  wire reload = (action == 1 && !stop) || (action == 2 && stop);
  wire change = action == 3 && stop != last;
  wire [15:0] count_next = reload ? first :
      change ? (first == 0 ? 16'd0 : first - 1'b1) :
      remaining == 0 ? 16'd0 : decrement;

  always @(posedge clk) begin
    tick <= 0;
    rise <= 0;
    fall <= 0;
    if (!rst_n || !run) begin
      last <= 0;
      remaining <= mode[2] ? first : 0;
      level <= mode[2] && first == 0;
    end else if (mode[2]) begin
      if (limit_we || aux) begin
        remaining <= limit_we ? limit_data : first;
        level <= (limit_we ? limit_data : first) == 0;
      end else if (start) begin
        last <= stop;
        remaining <= count_next;
        level <= count_next == 0;
        tick <= remaining != 0 && count_next == 0;
      end
    end else if (stop) begin
      remaining <= 0;
      level <= 0;
    end else if (remaining == 0) begin
      if (start && |period) remaining <= first;
    end else if (step) begin
      if (action == 3 && aux)
        remaining <= {8'd0,phase_reload};
      else
        remaining <= expire ? period : decrement;
      tick <= expire;
      rise <= expire && !level;
      fall <= expire && level;
      level <= level ^ expire;
    end
  end
endmodule

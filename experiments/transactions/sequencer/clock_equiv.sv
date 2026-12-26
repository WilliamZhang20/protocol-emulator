// Compare the observable outputs after one disarmed configuration cycle.
module clock_equiv(input wire clk, start, stop, aux, enable, set_limit,
                   input wire [15:0] limit_data);
  (* anyconst *) reg [15:0] initial_count, period;
  (* anyconst *) reg [2:0] mode;
  (* anyconst *) reg [7:0] phase;
  reg [1:0] boot = 0;
  wire rst_n = boot != 0;
  wire run = boot == 2 && enable;
  wire limit_we = run && mode[2] && set_limit;
  reg [15:0] first;
  wire [16:0] far_value = {9'b0,phase} + {1'b0,period};
  wire [15:0] midpoint = {8'b0,phase} + (period >> 1);
  wire [97:0] state;
  wire running, prev, last;
  wire [15:0] count;
  wire [3:0] old_out, new_out;
  timer_pe #(.LIVE(0)) reference(
    .clk(clk), .rst_n(rst_n), .arm(run), .cfg_we(boot == 1),
    .cfg_first(initial_count), .cfg_period(period), .mode({13'b0,mode}),
    .phase({8'b0,phase}), .live_we(limit_we),
    .live_first(limit_data), .live_period(16'd1),
    .start(start), .stop(stop), .aux(aux), .running(running),
    .tick(old_out[0]), .level(old_out[1]), .rise(old_out[2]), .fall(old_out[3]),
    .f_state(state), .f_last(prev));
  local_clock dut(
    .clk(clk), .rst_n(rst_n), .run(run), .first(first), .period(period),
    .mode(mode), .start(start), .stop(stop), .aux(aux),
    .near_phase(phase == 0 ? 8'd1 : phase), .far_phase(far_value[7:0]),
    .boundary(midpoint[7:0]), .limit_we(limit_we), .limit_data(limit_data),
    .tick(new_out[0]), .level(new_out[1]), .rise(new_out[2]), .fall(new_out[3]),
    .f_count(count), .f_last(last));
  always @(posedge clk) begin
    if (boot < 2) boot <= boot + 1'b1;
    if (!rst_n) first <= initial_count;
    else if (limit_we) first <= limit_data;
    if (mode == 3) assume(initial_count < 256 && far_value < 256);
    if (boot == 2) begin
      assert(state[97:50] == {first,period,count});
      assert(state[1:0] == {mode[2] || (first!=0 && period!=0),1'b0});
      assert(running == (!mode[2] && count!=0));
      if (!mode[2]) assert(first == initial_count);
      if (running) assert(first != 0 && period != 0);
      if (mode == 3) assert(count < 256);
      if (mode[2]) assert(last == prev);
      assert(new_out == old_out);
    end
  end
endmodule

// Counter with limit one becomes a pair of registered LUTs.
module counter(input wire clk, start, stop, aux, enable);
  reg [1:0] boot = 0;
  wire rst_n = boot != 0;
  wire run = boot == 2 && enable;
  always @(posedge clk)
    if (boot < 2) boot <= boot + 1'b1;

  for (genvar i=0; i<2; i=i+1) begin: modes
    wire [3:0] loc;
    wire level, tick;
    wire [97:0] state;
    timer_pe #(.LIVE(0)) timer(
      .clk(clk), .rst_n(rst_n), .arm(run), .cfg_we(!run),
      .cfg_first(16'd1), .cfg_period(16'd1),
      .mode(i ? 16'd5 : 16'd4), .phase(16'b0), .live_we(1'b0),
      .live_first(16'b0), .live_period(16'b0),
      .start(start), .stop(stop), .aux(i ? 1'b0 : aux),
      .tick(tick), .level(level), .f_state(state));
    localparam [29:0] LEVEL = i ? 30'h400aaaa : 30'h203232;
    localparam [29:0] TICK = i ? 30'h200808 : 30'h200404;
    logic_pe #(.PAIRED_LUTS(1)) logic_unit(
      .clk(clk), .rst_n(rst_n), .run(run),
      .cfg({284'd0,TICK,LEVEL}),
      .in(i ? {4'b0,start,stop,stop,start} : {4'b0,start,aux,start,1'b0}),
      .hw(1'b0), .hdata(4'b0), .hmask(4'b0), .loc(loc));
    always @(posedge clk) if (boot == 2) begin
      assert(state[97:82] == 1);
      assert(state[65:50] == {15'b0,!level});
      assert(loc == {2'b0,tick,level});
    end
  end
endmodule

// Compare fixed-limit identities to the production timer. All input events
// may coincide. No assumptions on the protocol or the order of events.
module semantics(input wire clk, step, data, clear, enable);
  reg [1:0] boot = 0;
  always @(posedge clk) if (boot < 2) boot <= boot+1;
  wire run = boot == 2 && enable;
  reg [1:0] idle;
  reg third;
  always @(posedge clk) begin
    if (!run || clear) idle <= 0;
    else if (step) idle <= data ? 0 : (idle==3 ? 3 : idle+1);
    third <= run && !clear && step && !data && idle==2;
  end
  for (genvar i=0;i<4;i=i+1) begin: check
    localparam [15:0] N = i<2 ? 1 : i;
    localparam [15:0] MODE = i<2 ? 4+i : 6;
    wire tick, level;
    wire [97:0] state;
    timer_pe #(.LIVE(0)) ref_timer(
      .clk(clk), .rst_n(boot!=0), .arm(run), .cfg_we(!run),
      .cfg_first(N), .cfg_period(N), .mode(MODE), .phase(16'd0),
      .live_we(1'b0), .live_first(16'd0), .live_period(16'd0),
      .start(step), .stop(data), .aux(clear), .tick(tick), .level(level), .f_state(state));
    reg flag, pulse;
    always @(posedge clk) begin
      if (!run || clear) flag <= 0;
      else if (step) flag <= i==0 || data;
      pulse <= run && !clear && step && !flag && (i==0 || data);
      if (boot==2) begin
        assert(state[97:82]==N);
        if (i<2) begin
          assert(state[65:50]==!flag);
          assert(level==flag && tick==pulse);
        end else begin
          assert(state[65:50]==(idle>=N ? 0 : N-idle));
          assert(level==(idle>=N));
          if (i==3) assert(tick==third);
        end
      end
    end
  end
endmodule

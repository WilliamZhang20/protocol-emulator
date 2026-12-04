`default_nettype none
module tile_flex (
 input wire clk, rst_n, run, loaded,
 input wire cfg_strobe, cfg_sel, input wire [5:0] cfg_byte,
 input wire [7:0] cfg_data, input wire cfg_rn,
 input wire param_here, input wire [2:0] param_addr,
 input wire [15:0] param_data,
 input wire [51:0] source, input wire narrow,
 output wire [3:0] locals, input wire seen_clear,
 output wire [3:0] seen
);
 wire flex_mode_logic;
 config_latch mode_latch(.d(cfg_data[0]), .en(cfg_strobe && cfg_sel && cfg_byte == 6'd30), .rn(cfg_rn), .q(flex_mode_logic));
 wire [3:0] logic_locals, timer_locals, logic_seen, timer_seen;
 tile_logic logic_tile(.clk(clk), .rst_n(rst_n), .run(run && flex_mode_logic),
  .cfg_strobe(cfg_strobe), .cfg_sel(cfg_sel), .cfg_byte(cfg_byte), .cfg_data(cfg_data), .cfg_rn(cfg_rn),
  .param_here(param_here && flex_mode_logic), .param_data(param_data),
  .source(source), .narrow(narrow), .locals(logic_locals), .seen_clear(seen_clear), .seen(logic_seen));
 tile_timer timer_tile(.clk(clk), .rst_n(rst_n), .run(run && !flex_mode_logic), .loaded(loaded),
  .cfg_strobe(cfg_strobe), .cfg_sel(cfg_sel), .cfg_byte(cfg_byte), .cfg_data(cfg_data), .cfg_rn(cfg_rn),
  .param_here(param_here && !flex_mode_logic), .param_addr(param_addr), .param_data(param_data),
  .source(source), .narrow(narrow), .locals(timer_locals), .seen_clear(seen_clear), .seen(timer_seen));
 assign locals = flex_mode_logic ? logic_locals : timer_locals;
 assign seen = flex_mode_logic ? logic_seen : timer_seen;
endmodule
`default_nettype wire

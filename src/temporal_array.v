`default_nettype none
// GRID12 tile ABI. Bytes 0..9 hold four packed operations, 24..30
// bind six events, clear, data and sample. Bytes 31..32 export four taps.
// Program storage and selectors can only change while execution is stopped.
module temporal_tile #(parameter integer ROLE=2)(
  input wire clk, rst_n, run, cfg_rn, cfg_strobe,
  input wire [5:0] cfg_byte, input wire [7:0] cfg_data,
  input wire param_we, input wire [15:0] param_data, input wire [59:0] source,
  output wire [3:0] locals, output reg [3:0] seen, input wire seen_clear,
  input wire tx_valid, input wire [15:0] tx_data, output wire tx_ready,
  output wire rx_valid, output wire [15:0] rx_data, input wire rx_ready,
  output wire fault
);
  wire [71:0] bindings;
  // F can scope busy to the entry row and observe completion tags
  // independently of the four routed outputs. Both modes default off.
  localparam [71:0] MASK=ROLE==2 ? {72{1'b1}} : 72'hffff_3fffffffffffff;
  config_block #(.BASE(24),.BYTES(9),.MASK(MASK)) selectors(
    .strobe(cfg_strobe),.addr({5'd0,cfg_byte}),.data(cfg_data),.rn(cfg_rn),.q(bindings));
  wire [8:0] s;
  // Use the same bank decode as the logic tiles for all nine input taps.
  sink_mux #(.SINKS(9)) sinks(.sel(bindings[53:0]),.narrow(1'b0),
    .source(source),.sinks(s));
  wire [3:0] pulse, pc;
  wire level,active,near_limit,serial;
  temporal_pe #(.ROLE(ROLE)) core(
    .clk(clk),.rst_n(rst_n),.run(run),.cfg_rn(cfg_rn),.cfg_strobe(cfg_strobe),
    .cfg_addr(cfg_byte),.cfg_data(cfg_data),.param_we(param_we),.param_data(param_data),
    .events(s[5:0]),.clear(s[6]),.din(s[7]),.sample(s[8]),
    .tx_valid(tx_valid),.tx_data(tx_data),.tx_ready(tx_ready),
    .rx_valid(rx_valid),.rx_data(rx_data),.rx_ready(rx_ready),.fault(fault),
    .serial(serial),.pulse(pulse),.level(level),.active(active),.near_limit(near_limit),.pc_out(pc));
  // Only registered state may feed back into the event network.
  wire busy=active && (ROLE!=2 || !bindings[54] || pc[1:0]==0);
  wire [3:0] observed=ROLE==2 && bindings[55] ? pulse : locals;
  wire [15:0] results={pulse[0] && !level,pulse[0] && level,pc[1:0],fault,rx_valid,rx_data[0],serial,
                       near_limit,busy,level,pulse,1'b0};
  for (genvar k=0;k<4;k=k+1) begin: output_tap
    fabric_tap tap(.a(results[bindings[56+4*k+:4]]),.x(locals[k]));
  end
  always @(posedge clk)
    if (!rst_n || !run || seen_clear) seen<=0;
    else seen<=seen | observed;
endmodule

module temporal_array(
  input wire clk, rst_n, run, cfg_rn, cfg_strobe, input wire [10:0] cfg_addr,
  input wire [7:0] cfg_data, input wire param_we, input wire [3:0] param_cell,
  input wire [15:0] param_data, input wire [41:0] events, input wire seen_clear,
  output wire [47:0] taps, seen,
  input wire [11:0] tx_valid, rx_ready, input wire [191:0] tx_data,
  output wire [11:0] tx_ready, rx_valid, fault, output wire [191:0] rx_data
);
  // Row-major physical roles. Each island has two L sites and four programmable sites.
  localparam [95:0] ROLES="LTSLSLFTTFLS";
  wire [719:0] sources;
  wire write_cfg=cfg_strobe && !run;
  temporal_grid grid(.cfg_strobe(write_cfg),.cfg_rn(cfg_rn),.cfg_addr(cfg_addr),
    .cfg_data(cfg_data),.taps(taps),.events(events),.sources(sources));
  for (genvar p=0;p<12;p=p+1) begin: cell_block
    localparam [7:0] KIND=ROLES[8*(11-p)+:8];
    wire sel=cfg_addr[10:6]==p;
    wire here=param_we && param_cell==p;
    if (KIND=="L") begin: paired
      tile_logic #(.PAIRED_LUTS(1)) tile(.clk(clk),.rst_n(rst_n),.run(run),
        .cfg_strobe(write_cfg),.cfg_sel(sel),.cfg_byte(cfg_addr[5:0]),.cfg_data(cfg_data),
        .cfg_rn(cfg_rn),.param_here(here),.param_data(param_data),
        .source(sources[60*p+:60]),.narrow(1'b0),.locals(taps[4*p+:4]),
        .seen_clear(seen_clear),.seen(seen[4*p+:4]));
      assign {tx_ready[p],rx_valid[p],fault[p],rx_data[16*p+:16]}=19'd0;
    end else begin: programmable
      temporal_tile #(.ROLE(KIND=="T" ? 0 : KIND=="S" ? 1 : 2)) tile(
        .clk(clk),.rst_n(rst_n),.run(run),.cfg_strobe(write_cfg && sel),
        .cfg_byte(cfg_addr[5:0]),.cfg_data(cfg_data),.cfg_rn(cfg_rn),
        .param_we(here),.param_data(param_data),.source(sources[60*p+:60]),
        .locals(taps[4*p+:4]),.seen_clear(seen_clear),.seen(seen[4*p+:4]),
        .tx_valid(tx_valid[p]),.tx_data(tx_data[16*p+:16]),.tx_ready(tx_ready[p]),
        .rx_valid(rx_valid[p]),.rx_data(rx_data[16*p+:16]),.rx_ready(rx_ready[p]),.fault(fault[p]));
    end
  end
endmodule
`default_nettype wire

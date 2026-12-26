`default_nettype none
// Each direction depends only on its straight predecessor. Vertical lanes
// can additionally consume horizontal arrivals. There are no reverse turns.
module temporal_switch #(parameter integer SITE=0)(
  input wire cfg_strobe, cfg_rn, input wire [10:0] cfg_addr, input wire [7:0] cfg_data,
  input wire [3:0] taps, input wire [13:0] arrivals,
  output wire [13:0] links
);
  localparam integer X=SITE%4, Y=SITE/4;
  localparam [55:0] MASK={{16{Y<2}}, {16{Y>0}}, {3{X>0 ? 4'h7 : 4'h0}},
                         {3{X<3 ? 4'h7 : 4'h0}}};
  wire [55:0] code;
  config_block #(.BASE(768+7*SITE), .BYTES(7), .MASK(MASK)) routes(
    .strobe(cfg_strobe),.addr(cfg_addr),.data(cfg_data),.rn(cfg_rn),.q(code));
  for (genvar k=0;k<14;k=k+1) begin: lane
    if (MASK[k*4+:4]!=0) begin: connected
      wire [9:0] candidates;
      if (k<3) assign candidates={7'd0,arrivals[2:0]};
      else if (k<6) assign candidates={7'd0,arrivals[5:3]};
      else if (k<10) assign candidates=arrivals[9:0];
      else assign candidates={arrivals[13:10],arrivals[5:0]};
      wire selected;
      grid_track mux(.taps(taps),.arrivals(candidates),.code(code[k*4+:4]),.result(selected));
      switch_track_buf track(.a(selected),.x(links[k]));
    end else assign links[k]=0;
  end
endmodule

module temporal_grid(
  input wire cfg_strobe, cfg_rn, input wire [10:0] cfg_addr, input wire [7:0] cfg_data,
  input wire [47:0] taps, input wire [41:0] events,
  output wire [719:0] sources
);
  wire [13:0] links [0:11] /* verilator split_var */;
  for (genvar p=0;p<12;p=p+1) begin: site
    wire [13:0] arrivals;
    if (p%4>0) assign arrivals[2:0]=links[p-1][2:0];
    else assign arrivals[2:0]=0;
    if (p%4<3) assign arrivals[5:3]=links[p+1][5:3];
    else assign arrivals[5:3]=0;
    if (p<8) assign arrivals[9:6]=links[p+4][9:6];
    else assign arrivals[9:6]=0;
    if (p>=4) assign arrivals[13:10]=links[p-4][13:10];
    else assign arrivals[13:10]=0;
    temporal_switch #(.SITE(p)) sw(.cfg_strobe(cfg_strobe),.cfg_rn(cfg_rn),
      .cfg_addr(cfg_addr),.cfg_data(cfg_data),.taps(taps[p*4+:4]),
      .arrivals(arrivals),.links(links[p]));
    assign sources[60*p+:60]={events,arrivals,taps[4*p+:4]};
  end
endmodule
`default_nettype wire

  wire [15:0] step_cfg = format_words[16+:16];
  wire [15:0] io_cfg = format_words[32+:16];
  wire [15:0] burst_cfg = format_words[48+:16];
  wire [15:0] coder2_cfg = format_words[80+:16];
  wire [13:0] coder2_write = TILE_LINES ? {coder2_cfg[13:5],
      3'b0, level_sel(coder2_cfg[4:0])} : coder2_cfg[13:0];

  // Frame length and framing change during JTAG and SWD transactions.
  reg [15:0] active_frame;
  assign frame = active_frame;
  always @(posedge clk)
    if (!rst_n) active_frame <= 0;
    else if (cfg_we && cfg_addr == 1) active_frame <= cfg_data;
  assign frame_next = cfg_we && cfg_addr == 1 ? cfg_data : frame;
  // The connection block already selected the sources. Locally select
  // shift or sample, disable a sink, or delay sampling by one cycle.
  assign step = {step_cfg[12],3'b0,step_cfg[8:7],1'b0,4'b0,step_cfg[1],1'b0};
  assign io = {io_cfg[13:11],4'b0,io_cfg[6],5'b0,io_cfg[0]};
  assign burst = {burst_cfg[13],4'b0,{2{burst_cfg[7]}},burst_cfg[6:5],3'b0,burst_cfg[1],1'b0};
  assign coder = format_words[79:64];
  assign coder2 = coder2_write;

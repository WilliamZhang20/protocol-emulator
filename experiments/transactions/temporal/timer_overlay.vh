  // Verification-only adapter. Original timer outputs are the oracle.
  wire [7:0] enabled;
  config_block #(.BASE(60)) valid_program(.strobe(cfg_strobe && cfg_sel),
    .addr({5'b0,cfg_byte}),.data(cfg_data),.rn(cfg_rn),.q(enabled));
  wire [5:0] addr = cfg_byte>=54 ? cfg_byte-54 :
                    cfg_byte>=52 ? cfg_byte : cfg_byte+2;
  wire write = cfg_byte>=46 && cfg_byte<60 && cfg_byte!=50 && cfg_byte!=51;
  wire [3:0] p;
  wire l;
  wire count_mode=pe_cfg[34];
  wire advance=count_mode ? s[0] : pe_cfg[32] && !pe_cfg[33] ? s[2] :
               pe_cfg[33] || !s[2];
  phase_pe #(.ROLE(0),.DEPTH(2)) programmable(
    .clk(clk), .rst_n(rst_n), .cfg_rn(cfg_rn), .run(run),
    .cfg_strobe(cfg_strobe && cfg_sel && write),.cfg_addr(addr),.cfg_data(cfg_data),
    .param_we(!loaded || live_we),.param_data(loaded ? param_data : pe_cfg[15:0]),
    .events({4'b0,advance,s[0]}), .clear(count_mode ? s[2] : s[1]),
    .din(s[1] ^ pe_cfg[33]),.sample(!count_mode && pe_cfg[33:32]==3 && s[2]),
    .tx_valid(1'b0),.tx_data(16'b0),.rx_ready(1'b1),.pulse(p),.level(l),.active(),
    .tx_ready(),.serial(),.rx_data(),.rx_valid(),.fault(),.near_limit(),.pc_out());
  wire [3:0] result = count_mode ? {2'b0,p[0],l} : {p[0] && !l,p[0] && l,l,p[0]};
  wire [3:0] original = count_mode ? {2'b0,tick,level} : {fall,rise,level,tick};
  assign locals=enabled[0] ? result : original;
  reg checked;
  always @(posedge clk) begin
    checked<=rst_n && run;
    if (rst_n && checked && run && enabled[0] && result!==original)
      $fatal(1,"%m timer mismatch cfg=%h step=%b got=%h want=%h",pe_cfg[63:0],s,result,original);
  end

  wire [7:0] enabled;
  config_block #(.BASE(23)) valid_program(.strobe(cfg_strobe && cfg_sel),
    .addr({5'b0,cfg_byte}),.data(cfg_data),.rn(cfg_rn),.q(enabled));
  wire [3:0] p;
  wire busy;
  phase_pe #(.ROLE(2),.DEPTH(1)) programmable(
    .clk(clk), .rst_n(rst_n), .cfg_rn(cfg_rn), .run(run),
    .cfg_strobe(cfg_strobe && cfg_sel && ((cfg_byte>=20 && cfg_byte<=22) || cfg_byte==46)),
    .cfg_addr(cfg_byte==46 ? 6'd48 : cfg_byte-6'd20),
    .cfg_data(cfg_byte==46 ? {4'b0,cfg_data[3:0]}+8'd1 : cfg_data),
    .param_we(1'b0), .param_data(16'b0), .events({5'b0,s[0]}),
    .clear(1'b0),.din(1'b0),.sample(1'b0),.tx_valid(1'b0),.tx_data(16'b0),
    .rx_ready(1'b1),.pulse(p),.active(busy),.level(),
    .tx_ready(),.serial(),.rx_data(),.rx_valid(),.fault(),.near_limit(),.pc_out());
  assign locals=enabled[0] ? {busy,out,p[0],pulse_q[0]} : {active,out,pulse_q};
  always @(posedge clk)
    if (rst_n && run && enabled[0] && {busy,p[0]}!=={active,pulse_q[1]})
      $fatal(1,"%m delay mismatch");

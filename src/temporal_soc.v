`default_nettype none
// GRID12 keeps the host pin protocol and parameter interface.
module temporal_soc (
  input  wire          clk,
  input  wire          rst_n,
  input  wire          run_req,
  input  wire          mesh_hold,
  input  wire [3:0]    host_ev,
  output wire [71:0]   seen,
  input  wire          seen_clear,
  input  wire          param_we,
  input  wire [3:0]    param_cell,
  input  wire [2:0]    param_addr,
  input  wire [15:0]   param_data,
  input  wire          cfg_strobe,      // configuration: the store's staged write
  input  wire [10:0]   cfg_addr,
  input  wire [7:0]    cfg_data,
  input  wire          cfg_rn,
  input  wire [527:0]  cfg_top,
  input  wire [7:0]    pins,
  output wire [7:0]    pad_oe,
  output wire [7:0]    pad_out,
  output wire          ready,
  // host memory port
  input  wire          host_req,
  input  wire          host_we,
  input  wire [10:0]   host_addr,
  input  wire [7:0]    host_wdata,
  output wire          host_ready,
  output wire          host_rvalid,
  output wire [7:0]    host_rdata,
  // streams
  input  wire          rd_start,
  input  wire [10:0]   rd_base,
  input  wire [10:0]   rd_length,
  output wire          rd_active, rd_locked,
  output wire          rd_done,
  input  wire          wr_start,
  input  wire [10:0]   wr_base,
  input  wire [10:0]   wr_length,
  output wire          wr_active,
  output wire          wr_done,
  output wire [10:0]   wr_count,
  input  wire          rd2_start, wr2_start,
  input  wire [10:0]  rd2_base, rd2_length, wr2_base, wr2_length,
  output wire          rd2_active, rd2_done, wr2_active, wr2_done,
  output wire [17:0]  page_counts,
  output wire [10:0]  wr2_count,

  // packet descriptors
  output wire [2:0]    pk_count,
  output wire [10:0]   pk_end,
  output wire          pk_err,
  output wire          pk_overflow,
  input  wire          pk_pop,
  // shifter bytes for the host
  output wire [14:0]   host_valid,
  output wire [119:0]  host_byte,
  output wire [14:0]   held_full,
  input  wire [14:0]   rx_pop,
  output wire [14:0]   rx_full,
  output wire [14:0]   rx_over,
  output wire [119:0]  rx_hold
);
  wire enabled=rst_n && !mesh_hold;
  reg loaded;
  always @(posedge clk) loaded<=enabled;
  assign ready=loaded && enabled;
  wire run=run_req && ready;
  wire [47:0] taps;
  wire [11:0] io_events, fault, tx_valid, tx_ready, rx_valid, rx_ready;
  wire [191:0] tx_data, rx_data;
  wire [1:0] available, take, last, offer, space, read_error, write_error;
  wire [15:0] outgoing, incoming;
  wire [15:0] io_all;
  wire [41:0] events={8'b0,io_all[15:12],write_error,read_error,wr2_done,wr_done,rd2_done,rd_done,
                      space,last,available,host_ev,io_events};
  temporal_array array(.clk(clk),.rst_n(enabled),.run(run),.cfg_rn(cfg_rn),
    .cfg_strobe(cfg_strobe),.cfg_addr(cfg_addr),.cfg_data(cfg_data),
    .param_we(param_we && param_addr==0),.param_cell(param_cell),.param_data(param_data),
    .events(events),.seen_clear(seen_clear),.taps(taps),.seen(seen[47:0]),
    .tx_valid(tx_valid),.tx_ready(tx_ready),.tx_data(tx_data),
    .rx_valid(rx_valid),.rx_ready(rx_ready),.rx_data(rx_data),.fault(fault));
  assign seen[59:48]=fault;

  // Four I/O units serve all eight pins. Three units retain sticky event bits.
  wire [319:0] io_cfg;
  wire [15:0] pad_sources, io_seen;
  wire [63:0] pad_pool={14'd0,taps,2'b10};
  config_block #(.BASE(856),.BYTES(40),.MASK({4{4'b0,{76{1'b1}}}})) pads(
    .strobe(cfg_strobe && !run),.addr(cfg_addr),.data(cfg_data),.rn(cfg_rn),.q(io_cfg));
  for (genvar j=0;j<16;j=j+1) begin: driver
    assign pad_sources[j]=pad_pool[io_cfg[80*(j/4)+52+6*(j%4)+:6]];
  end
  edge_io #(.UNITS(4)) edge_units(.clk(clk),.run(run),.cfg(io_cfg),
`ifdef GRID15
    .pad_sources(pad_sources),
`else
    .grid_locals({12'd0,taps}),
`endif
    .locals(io_all),.seen_clear(seen_clear),.seen(io_seen),
    .pins(pins),.host_ev(host_ev),.pad_oe(pad_oe),.pad_out(pad_out));
  assign io_events=io_all[11:0];
  assign seen[71:60]=io_seen[11:0];

  temporal_memory memory(.clk(clk),.rst_n(rst_n),.host_req(host_req),.host_we(host_we),
    .host_addr(host_addr),.host_wdata(host_wdata),.host_ready(host_ready),
    .host_rvalid(host_rvalid),.host_rdata(host_rdata),
    .rd_start({rd2_start,rd_start}),.wr_start({wr2_start,wr_start}),
    .rd_base({rd2_base,rd_base}),.rd_length({rd2_length,rd_length}),
    .wr_base({wr2_base,wr_base}),.wr_length({wr2_length,wr_length}),
    .rd_active({rd2_active,rd_active}),.rd_done({rd2_done,rd_done}),.rd_error(read_error),
    .wr_active({wr2_active,wr_active}),.wr_done({wr2_done,wr_done}),.wr_error(write_error),
    .rd_valid(available),.rd_ready(take),.rd_data(outgoing),.rd_last(last),
    .wr_valid(offer),.wr_ready(space),.wr_data(incoming),.wr_count({wr2_count,wr_count}));
  assign rd_locked=rd_active;
  // Each island binds one reader and one writer to local serial-capable sites.
  // A zero endpoint disables the stream. Other values are one-based site IDs.
  wire [31:0] bindings;
  config_block #(.BASE(852),.BYTES(4)) endpoints(.strobe(cfg_strobe && !run),
    .addr(cfg_addr),.data(cfg_data),.rn(cfg_rn),.q(bindings));
  wire [11:0] sending, receiving;
  wire [11:0] tx_match, rx_match;
  wire [7:0] rx_bytes [0:11];
  localparam [95:0] ROLES="LTSLSFFTTLLS";
  for (genvar p=0;p<12;p=p+1) begin: port
    localparam integer SIDE=(p%4)/2;
    localparam [7:0] ROLE=ROLES[8*(11-p)+:8];
    if (ROLE=="F" || ROLE=="S") begin: serial
      wire [7:0] tx_cfg=bindings[16*SIDE+:8], rx_cfg=bindings[16*SIDE+8+:8];
      wire from_dma=tx_cfg[3:0]==p+1;
      wire to_dma=rx_cfg[3:0]==p+1;
      reg full;
      reg [7:0] mailbox;
      wire put=param_we && param_cell==p && param_addr==7;
      always @(posedge clk)
        if (!enabled) begin full<=0; mailbox<=0; end
        else if (put) begin full<=1; mailbox<=param_data[7:0]; end
        else if (!from_dma && tx_ready[p]) full<=0;
      wire [7:0] byte_in=from_dma ? outgoing[8*SIDE+:8] : mailbox;
      wire [7:0] byte_out=rx_cfg[6] ? rx_data[16*p+1+:8] : rx_data[16*p+:8];
      wire [7:0] reverse_in, reverse_out;
      for (genvar k=0;k<8;k=k+1) begin: reverse
        assign reverse_in[k]=byte_in[7-k];
        assign reverse_out[k]=byte_out[7-k];
      end
      wire [7:0] payload=tx_cfg[4] ? reverse_in : byte_in;
      assign tx_data[16*p+:16]=tx_cfg[5] ? {1'b0,payload,7'h7f} :
                                  {payload,from_dma && !last[SIDE],7'b0};
      assign tx_valid[p]=from_dma ? available[SIDE] : full;
      assign tx_match[p]=from_dma && tx_ready[p];
      assign rx_bytes[p]=rx_cfg[4] ? reverse_out : byte_out;
      assign rx_ready[p]=to_dma ? space[SIDE] : from_dma || rx_cfg[5] || rx_pop[p];
      assign rx_match[p]=to_dma && rx_valid[p];
      assign sending[p]=full;
      assign receiving[p]=!to_dma && rx_valid[p];
    end else begin: unused
      assign {tx_data[16*p+:16],tx_valid[p],rx_ready[p],tx_match[p],rx_match[p],
              rx_bytes[p],sending[p],receiving[p]}=30'b0;
    end
    assign rx_hold[8*p+:8]=rx_bytes[p];
  end
  for (genvar b=0;b<2;b=b+1) begin: island
    localparam [11:0] MEMBERS=b==0 ? 12'h333 : 12'hccc;
    assign take[b]=|(tx_match & MEMBERS);
    assign offer[b]=|(rx_match & MEMBERS);
    reg [7:0] data;
    always @* begin
      data=0;
      for (integer j=0;j<12;j=j+1)
        if (MEMBERS[j] && rx_match[j]) data=data | rx_bytes[j];
    end
    assign incoming[8*b+:8]=data;
  end
  assign held_full={3'd0,sending};
  assign rx_full={3'd0,receiving};
  assign rx_hold[119:96]=0;
  assign rx_over={3'd0,fault};
  assign host_valid=rx_full;
  assign host_byte=rx_hold;
  assign page_counts=0;
  assign pk_count=0;
  assign pk_end=0;
  assign pk_err=0;
  assign pk_overflow=0;
endmodule
`default_nettype wire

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
  wire [1:0] tx_want;
  wire [7:0] tail_byte;
  wire tail_valid, checking, failed;
  wire [71:0] checksum;
  wire equal_run=checksum[71:64]==8'h20;
  wire consume;
  wire [3:0] packed_width;
  assign take={tx_want[1],equal_run ? consume : tx_want[0] && !tail_valid};
  wire [15:0] io_all;
  reg match, mismatch;
  wire primary_match, secondary_match, crc_serial;
  wire [41:0] events={3'b0,crc_serial,secondary_match,primary_match,io_all[15:12],mismatch,match,write_error,read_error,wr2_done,wr_done,rd2_done,rd_done,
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

  wire page_valid, page_ready;
  wire [8:0] page_offset;
  wire [7:0] page_data;
  wire page_mode;
  wire linear_active,linear_done;
  wire [10:0] linear_count;
  // Compare the accepted RX byte before filtering. The one-entry gate
  // absorbs DMA stalls and a closed gate consumes the word without a write.
  wire [31:0] filter_cfg;
  config_block #(.BASE(290),.BYTES(4),.MASK(32'h7f7fffff)) filter_config(
    .strobe(cfg_strobe && !run),.addr(cfg_addr),.data(cfg_data),.rn(cfg_rn),.q(filter_cfg));
  wire [63:0] tap_pool={16'd0,taps};
  wire gated=filter_cfg[22];
  wire gate_open=tap_pool[filter_cfg[21:16]];
  wire learn=filter_cfg[30] && tap_pool[filter_cfg[29:24]];
  reg pending, learned, capture;
  reg [7:0] buffered, captured, reference;
  wire [1:0] accept={space[1],gated ? !pending : space[0]};
  wire transfer=offer[0] && accept[0];
  wire [7:0] expected=learned ? reference : filter_cfg[7:0];
  wire equal=((incoming[7:0]^expected) & filter_cfg[15:8])==0;
  always @(posedge clk) begin
    match<=run && transfer && equal;
    mismatch<=run && transfer && !equal;
    capture<=run && transfer && learn;
    if (!run) begin
      pending<=0;
      learned<=0;
    end else begin
      if (space[0]) pending<=0;
      if (transfer && gated && gate_open) begin
        buffered<=incoming[7:0];
        pending<=1;
      end
      if (transfer && learn) captured<=incoming[7:0];
      if (capture) begin
        learned<=1;
        reference<=captured;
      end
    end
  end
  wire [7:0] policy;
  wire packet_fault, reject, wait_end, skip_crc, retry, commit_packet;
  // Keep the descriptor and its SRAM range locked through acknowledgement.
  // A retry reuses the existing DMA engine after the previous byte drains.
  wire reader_busy, reader_done;
  reg reserved;
  wire launch = rd_start || (retry && reserved && !reader_busy && !available[0]);
  always @(posedge clk)
    if (!enabled || commit_packet || read_error[0]) reserved <= 0;
    else if (policy[2] && rd_start) reserved <= 1;
  assign rd_active = reader_busy || reserved;
  assign rd_done = policy[2] ? commit_packet : reader_done;
  temporal_memory memory(.page_valid(page_valid),.page_ready(page_ready),
    .page_offset(page_offset),.page_data(page_data),.clk(clk),.rst_n(rst_n),.host_req(host_req),.host_we(host_we),
    .host_addr(host_addr),.host_wdata(host_wdata),.host_ready(host_ready),
    .host_rvalid(host_rvalid),.host_rdata(host_rdata),
    .rd_start({rd2_start,launch}),.wr_start({wr2_start && !page_mode,wr_start}),
    .rd_base({rd2_base,rd_base}),.rd_length({rd2_length,rd_length}),
    .wr_base({wr2_base,wr_base}),.wr_length({wr2_length,wr_length}),
    .rd_active({rd2_active,reader_busy}),.rd_done({rd2_done,reader_done}),.rd_error(read_error),
    .wr_active({linear_active,wr_active}),.wr_done({linear_done,wr_done}),.wr_error(write_error),
    .rd_valid(available),.rd_ready(take),.rd_data(outgoing),.rd_last(last),
    .wr_valid({offer[1],gated ? pending : offer[0]}),.wr_ready(space),
    .wr_data({incoming[15:8],gated ? buffered : incoming[7:0]}),.wr_count({linear_count,wr_count}));
  assign rd_locked=rd_active;
  // Each island binds one reader and one writer to local serial-capable sites.
  // A zero endpoint disables the stream. Other values are one-based site IDs.
  wire [31:0] bindings;
  config_block #(.BASE(852),.BYTES(4)) endpoints(.strobe(cfg_strobe && !run),
    .addr(cfg_addr),.data(cfg_data),.rn(cfg_rn),.q(bindings));
  // The high nibble of RX1 selects a second independently backpressured page.
  wire [3:0] page0=bindings[27:24], page1=bindings[31:28];
  assign page_mode=|page1;
  reg armed;
  always @(posedge clk)
    if (!enabled || !page_mode) armed<=0;
    else if (wr2_start) armed<=wr2_base==1536 && wr2_length==512;
  wire [1:0] page_grant;
  wire [11:0] sending, receiving;
  wire [11:0] tx_match, rx_match;
  wire [7:0] rx_bytes [0:11];
  wire [7:0] page_bytes [0:15];
  for (genvar n=0;n<16;n=n+1) begin: page_source
    if (n>0 && n<=12 && ((n-1)%4)>=2) assign page_bytes[n]=rx_bytes[n-1];
    else assign page_bytes[n]=0;
  end
  wire [15:0] page_requests={3'b0,rx_valid & 12'hccc,1'b0};
  page_rx pages(.clk(clk),.run(armed && enabled),
    .request({page_requests[page1],page_requests[page0]}),
    .bytes({page_bytes[page1],page_bytes[page0]}),.grant(page_grant),.counts(page_counts),
    .valid(page_valid),.ready(page_ready),.data(page_data),.offset(page_offset));
  assign wr2_done=page_mode ? armed && page_counts[8] && page_counts[17] : linear_done;
  assign wr2_active=page_mode ? armed && !wr2_done : linear_active;
  assign wr2_count=page_mode ? {2'b0,page_counts[8:0]}+{2'b0,page_counts[17:9]} : linear_count;
  localparam [95:0] ROLES="LTSLSLFTTFLS";
  for (genvar p=0;p<12;p=p+1) begin: port
    localparam integer SIDE=(p%4)/2;
    localparam [7:0] ROLE=ROLES[8*(11-p)+:8];
    if (ROLE=="F" || ROLE=="S") begin: serial
      wire [7:0] tx_cfg=bindings[16*SIDE+:8], rx_cfg=bindings[16*SIDE+8+:8];
      // Byte format belongs to the site, including host-fed streams.
      wire [7:0] fmt;
      config_block #(.BASE(64*p+33)) framing(.strobe(cfg_strobe && !run),
        .addr(cfg_addr),.data(cfg_data),.rn(cfg_rn),.q(fmt));
      wire from_dma=tx_cfg[3:0]==p+1;
      wire paged=SIDE==1 && page_mode && (page0==p+1 || page1==p+1);
      wire to_dma=rx_cfg[3:0]==p+1 && !paged;
      reg full;
      reg [7:0] mailbox;
      wire put=param_we && param_cell==p && param_addr==7;
      always @(posedge clk)
        if (!enabled) begin full<=0; mailbox<=0; end
        else if (put) begin full<=1; mailbox<=param_data[7:0]; end
        else if (!from_dma && tx_ready[p]) full<=0;
      wire [7:0] stream_byte=SIDE==0 && tail_valid ? tail_byte : outgoing[8*SIDE+:8];
      wire [7:0] byte_in=from_dma ? stream_byte : mailbox;
      wire [7:0] byte_out=fmt[3] ? rx_data[16*p+2+:8] :
                          fmt[2] ? rx_data[16*p+1+:8] : rx_data[16*p+:8];
      wire [7:0] reverse_in, reverse_out;
      for (genvar k=0;k<8;k=k+1) begin: reverse
        assign reverse_in[k]=byte_in[7-k];
        assign reverse_out[k]=byte_out[7-k];
      end
      wire [7:0] payload=fmt[0] ? reverse_in : byte_in;
      wire parity=(^payload) ^ fmt[5];
      reg [2:0] alignment;
      wire trailer;
      temporal_uart_trailer uart_stop(fmt[7], alignment, fmt[4], parity, trailer);
      // A fixed high trailer releases the line during a peer-owned slot.
      // A two-bit prefix supports request-to-send followed by a start bit.
      assign tx_data[16*p+:16]=fmt[1] && fmt[3] ? {2'b00,payload,parity,5'h1f} :
                                  fmt[1] ? {1'b0,payload,trailer,6'h3f} :
                                  SIDE==0 && from_dma && equal_run ? {payload,4'd0,packed_width} :
                                  {payload,fmt[4] || (from_dma && !last[SIDE]),7'b0};
      assign tx_valid[p]=from_dma ? ((SIDE==0 && tail_valid) ||
                       (available[SIDE] && (SIDE!=0 || !equal_run))) : full;
      assign tx_match[p]=from_dma && tx_ready[p];
      always @(posedge clk)
        if (!enabled) alignment<=0;
        else if (param_we && param_cell==p && param_addr==0)
          alignment<= -param_data[2:0];
      assign rx_bytes[p]=fmt[0] ? (reverse_out >> (fmt[7] ? alignment : 3'd0)) : byte_out;
      wire host_rx=!paged && !to_dma && !fmt[6];
      reg held;
      reg [7:0] front;
      wire front_ready, capture, next_held;
      temporal_host_capture queue(enabled,host_rx,held,rx_valid[p],rx_pop[p],
                                  {next_held,capture,front_ready});
      always @(posedge clk) begin
        held<=next_held;
        if (capture) front<=rx_bytes[p];
      end
      assign rx_hold[8*p+:8]=held ? front : rx_bytes[p];
      assign rx_ready[p]=paged ? page_grant[page1==p+1] : to_dma ? accept[SIDE] : fmt[6] || front_ready;
      assign rx_match[p]=to_dma && rx_valid[p];
      assign sending[p]=full;
      assign receiving[p]=host_rx && (held || rx_valid[p]);
    end else begin: unused
      assign rx_hold[8*p+:8]=0;
      assign {tx_data[16*p+:16],tx_valid[p],rx_ready[p],tx_match[p],rx_match[p],
              rx_bytes[p],sending[p],receiving[p]}=30'b0;
    end

  end
  for (genvar b=0;b<2;b=b+1) begin: island
    localparam [11:0] MEMBERS=b==0 ? 12'h333 : 12'hccc;
    assign tx_want[b]=|(tx_match & MEMBERS);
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
  // An external packet delimiter is sampled independently of byte traffic.
  // Count accepted bytes, including the local writer FIFO. Host readback
  // waits for wr_count to reach the descriptor before accessing SRAM.
  wire [7:0] delimiter;
  config_block #(.BASE(294)) packet_config(
    .strobe(cfg_strobe && !run),.addr(cfg_addr),.data(cfg_data),.rn(cfg_rn),.q(delimiter));
  // 01xxxxxx selects per-transfer packet metadata. Check the original
  // trailer before it is stripped from the primary writer's byte.
  wire [3:0] rx_id=bindings[11:8]-1'b1;
  wire [191:0] selected_word=rx_data >> {rx_id,4'b0};
  wire [1:0] trailer=selected_word[1:0];
  wire tagged_word=delimiter[7:6]==2'b01;
  wire word_error=tagged_word && transfer && !delimiter[1] &&
    (delimiter[0] ? !(^incoming[7:0] ^ trailer[0]) :
                     ((^incoming[7:0] ^ trailer[1]) || !trailer[0]));
  wire delimiter_high=tagged_word ? transfer && (!delimiter[1] || !tap_pool[{rx_id,2'b11}]) :
                      delimiter[7] ? tap_pool[delimiter[5:0]] :
                      delimiter[4] && io_all[delimiter[3:0]];
  config_block #(.BASE(295),.BYTES(9)) fcs_config(
    .strobe(cfg_strobe && !run),.addr(cfg_addr),.data(cfg_data),.rn(cfg_rn),.q(checksum));
  reg pending_end;
  config_block #(.BASE(310),.MASK(8'h3f)) packet_rules(
    .strobe(cfg_strobe && !run),.addr(cfg_addr),.data(cfg_data),.rn(cfg_rn),.q(policy));
  reg buffered_valid;
  reg [7:0] buffered_byte;
  wire at_end=(delimiter_high || pending_end) && !checking;
  wire boundary=at_end && !wait_end;
  // Compare exactly three bytes after a one-byte prefix. End-of-packet
  // results persist through the turnaround interval, even after CRC restart.
  wire [23:0] header;
  config_block #(.BASE(311),.BYTES(3)) header_config(
    .strobe(cfg_strobe && !run),.addr(cfg_addr),.data(cfg_data),.rn(cfg_rn),.q(header));
  reg [2:0] position;
  reg different, header_ok, check_ok;
  wire [7:0] wanted=position==1 ? header[7:0] :
                    position==2 ? header[15:8] : header[23:16];
  always @(posedge clk) begin
    if (!run || wr_start) begin
      position<=0; different<=0; header_ok<=0; check_ok<=0;
    end else if (boundary && buffered_valid) begin
      header_ok<=policy[5] && position==4 && !different;
      check_ok<=checksum[70] && !failed;
      position<=0; different<=0;
    end else if (transfer) begin
      if (position!=5) position<=position+1'b1;
      if (position!=0 && incoming[7:0]!=wanted) different<=1;
    end
  end
  assign primary_match=!reject && (checksum[71] ? check_ok : header_ok);
  assign secondary_match=!reject && (checksum[71] ? header_ok : check_ok);
  packet_policy monitor(.clk(clk),.run(run),.policy(policy[4:0]),.pins(pins),
    .rx_active(tap_pool[{rx_id,2'b11}]),.valid(buffered_valid && (transfer || at_end)),
    .ready(1'b1),.word({1'b0,at_end,buffered_byte}),
    .tx_last(take[0] && last[0]),.fault(packet_fault),.wait_eop(wait_end),
    .skip_crc(skip_crc),.reject(reject),.retry(retry),.commit(commit_packet));
  always @(posedge clk) begin
    if (!run || boundary) buffered_valid<=0;
    else if (transfer) begin
      buffered_valid<=1;
      buffered_byte<=incoming[7:0];
    end
  end
  always @(posedge clk)
    if (!enabled || wr_start) pending_end<=0;
    else pending_end<=(delimiter_high || pending_end) && (checking || wait_end);
  wire [23:0] crc_route;
  wire [3:0] crc_control;
  config_block #(.BASE(314),.BYTES(3)) direct_routes(
    .strobe(cfg_strobe && !run),.addr(cfg_addr),.data(cfg_data),.rn(cfg_rn),.q(crc_route));
  for (genvar k=0;k<4;k=k+1) begin: direct_route
    assign crc_control[k]=tap_pool[crc_route[6*k+:6]];
  end
  temporal_fcs fcs(.control(crc_control),.serial(crc_serial),.clk(clk),.enabled(enabled),.rd_start(launch),.wr_start(wr_start),
    .tx_valid(available[0]),.consume(consume),.packed_width(packed_width),
    .cfg(checksum),.tx_take(tx_want[0] && (available[0] || tail_valid)),
    .tx_last(last[0]),.tx_byte(outgoing[7:0]),.rx_take(transfer),.rx_byte(incoming[7:0]),
    .boundary(boundary),.tail_valid(tail_valid),.tail_byte(tail_byte),
    .checking(checking),.failed(failed));
  temporal_packets packets(.clk(clk),.reset(!enabled || wr_start),
    .accepted(transfer && !gated),.boundary(boundary),.blocked(offer[0] && !accept[0]),
    .bad(word_error || packet_fault || (failed && !skip_crc) || |(fault & rx_match)),.pop(pk_pop),.count(pk_count),.last(pk_end),
    .error(pk_err),.overflow(pk_overflow));
endmodule

module temporal_packets(
  input wire clk, reset, accepted, boundary, blocked, bad, pop,
  output reg [2:0] count, output wire [10:0] last,
  output wire error, output reg overflow
);
  reg [10:0] bytes;
  reg nonempty, closing, damaged;
  reg [11:0] queue [0:3];
  assign {error,last}=queue[0];
  wire remove=pop && count!=0;
  wire [2:0] kept=count-{2'b0,remove};
  wire [10:0] next_bytes=bytes+{10'b0,accepted};
  wire finish=(boundary || closing) && !blocked && (accepted || nonempty);
  wire push=finish && kept<4;
  always @(posedge clk) begin
    if (reset) begin
      count<=0;
      overflow<=0;
      bytes<=0;
      nonempty<=0;
      damaged<=0;
      closing<=0;
      queue[0]<=0;
    end else begin
      count<=kept+{2'b0,push};
      bytes<=next_bytes;
      nonempty<=(nonempty || accepted) && !finish;
      closing<=(boundary || closing) && blocked;
      damaged<=(damaged || (bad && accepted)) && !finish;
      if (finish && !push) overflow<=1;
      if (remove) begin
        queue[0]<=count==1 ? 0 : queue[1];
        queue[1]<=queue[2];
        queue[2]<=queue[3];
      end
      if (push) queue[kept[1:0]]<={damaged || bad,next_bytes};
    end
  end
endmodule
`default_nettype wire

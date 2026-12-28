// Experimental byte plane. Descriptor 0 of each bank reads, 1..W write.
// The compiler supplies legal, disjoint local ranges and conflict-free slots.
// Change a route only after its descriptor drains. No event-network ports.
`default_nettype none
module rows #(parameter W=1, DUAL=0, PREFETCH=0, CRC=0, N=2*(1+W)) (
  input wire clk, rst_n, chain_read, chain_write,
  input wire [N-1:0] start,
  input wire [10*N-1:0] base,
  input wire [11*N-1:0] length,
  input wire [4*N-1:0] site,
  input wire [2*N-1:0] slot,
  input wire [1:0] period_minus_one,
  input wire [1:0] host_en, array_en,
  input wire host_req, host_we, input wire [10:0] host_addr,
  input wire [7:0] host_wdata,
  output wire host_ready, host_rvalid, output wire [7:0] host_rdata,
  input wire [95:0] rx_data, input wire [11:0] rx_valid, tx_ready,
  output wire [11:0] rx_ready, tx_valid, tx_last, output wire [95:0] tx_data,
  input wire [1:0] crc_clear, input wire [3:0] crc_route,
  input wire [63:0] crc_poly, crc_seed,
  output wire [89:0] crc_state,
  output wire [N-1:0] busy, done, last
);
  localparam D=1+W;
  reg [1:0] phase;
  wire [1:0] next_phase;
  row_schedule tick(rst_n,phase,period_minus_one,next_phase);
  always @(posedge clk) phase<=next_phase;

  wire [7:0] bank_out[0:1], head[0:1];
  wire [1:0] host_ack, host_return;
  wire [N-1:0] grant, returned, req, move;
  wire [10*N-1:0] address;
  wire [8*N-1:0] payload;
  wire [11:0] sink_ready;
  wire [11:0] select_site[0:N-1];
  wire [11:0] ready_mask[0:N-1], valid_mask[0:N-1];
  wire [7:0] to_bank[0:2], to_pe[0:2];
  assign host_ready=|host_ack;
  assign host_rvalid=|host_return;
  assign host_rdata=host_return[1] ? bank_out[1] : bank_out[0];

  for (genvar b=0;b<2;b=b+1) begin: edge_bank
    localparam K=b*D;
    stream_bank #(.CLIENTS(D+1)) bank(.clk(clk),.rst_n(rst_n),.enable(1'b1),
      .req({req[K+:D],host_req && host_en[b] && host_addr[10]==b}),
      .we({{W{1'b1}},1'b0,host_we}),
      .addr({address[10*K+:10*D],host_addr[9:0]}),
      .wdata({payload[8*K+:8*D],host_wdata}),
      .ready({grant[K+:D],host_ack[b]}),
      .rvalid({returned[K+:D],host_return[b]}),.rdata(bank_out[b]));
    assign payload[8*K+:8]=0;
    // A read transfers on row acceptance. A write commits on SRAM grant,
    // when its buffered payload is stable, even if the row has moved on.
    if (b<CRC && W==2) begin: checksum
      reg [44:0] state;
      wire [44:0] next;
      row_crc tap(!rst_n || crc_clear[b],crc_route[2*b+:2],
                  {grant[K+1+:2],move[K]}, {payload[8*(K+1)+:16],head[b]},
                  crc_poly[32*b+:32],crc_seed[32*b+:32],state,next);
      always @(posedge clk) state<=next;
      assign crc_state[45*b+:45]=state;
    end else assign crc_state[45*b+:45]=0;
  end

  for (genvar i=0;i<N;i=i+1) begin: stream
    localparam B=i/D;
    wire [3:0] p=site[4*i+:4];
    localparam READ=(i%D==0);
    reg [10:0] left;
    reg [9:0] cursor;
    reg complete;
    assign address[10*i+:10]=cursor;
    assign busy[i]=|left;
    assign done[i]=complete;
    assign last[i]=left==1;
    wire retire=i%D==0 ? move[i] : grant[i];
    wire [21:0] next_state;
    wire chained=(chain_write && i==N-1) || (chain_read && i==D);
    row_descriptor count(rst_n,start[i],chained,READ ? done[0] : done[W],
                         array_en[B],retire,base[10*i+:10],
                         length[11*i+:11],cursor,left,next_state);
    always @(posedge clk) {complete,left,cursor}<=next_state;

    reg pending, valid;
    reg [7:0] data;
    // Request is independent of grant. The two next-state bits consume grant.
    wire [2:0] credit /* verilator split_var */;
    row_credit flow(rst_n,READ,busy[i],valid,pending,grant[i],returned[i],move[i],credit);
    assign req[i]=credit[0];
    always @(posedge clk) {valid,pending}<=credit[2:1];
    row_tap route(phase,slot[2*i+:2],p,busy[i],READ,valid,pending,select_site[i]);
    assign valid_mask[i]=READ ? select_site[i] : 0;
    assign ready_mask[i]=READ ? 0 : select_site[i];
    if (READ) begin: reader
      assign head[B]=data;
      assign move[i]=|(valid_mask[i] & sink_ready);
      always @(posedge clk) if (returned[i]) data<=bank_out[B];
    end else begin: writer
      assign move[i]=|(ready_mask[i] & rx_valid);
      assign payload[8*i+:8]=data;
      always @(posedge clk) if (move[i]) data<=to_bank[p[3:2]];
    end
  end

  for (genvar r=0;r<3;r=r+1) begin: row
    wire [5:0] drivers={rx_ready[4*r+:4],|valid_mask[D][4*r+:4],|valid_mask[0][4*r+:4]};
    row_lane bus(DUAL!=0,{rx_data[32*r+:32],head[1],head[0]},drivers,{to_bank[r],to_pe[r]});
    for (genvar c=0;c<4;c=c+1) begin: tap
      localparam P=4*r+c;
      reg accept, present;
      always @* begin
        accept=0; present=0;
        for (integer i=0;i<N;i=i+1) begin
          accept=accept | ready_mask[i][P];
          present=present | valid_mask[i][P];
        end
      end
      assign rx_ready[P]=accept;
      wire final_byte=(valid_mask[0][P] && last[0] && !chain_read) ||
                       (valid_mask[D][P] && last[D]);
      if (PREFETCH) begin: skid
        reg occupied;
        reg [7:0] data;
        reg tail;
        wire next_occupied;
        row_buffer skid_control(rst_n,occupied,tx_ready[P],present,{next_occupied,sink_ready[P]});
        assign tx_valid[P]=occupied;
        assign tx_last[P]=tail;
        assign tx_data[8*P+:8]=data;
        always @(posedge clk) begin
          occupied<=next_occupied;
          if (sink_ready[P]) {tail,data}<={final_byte,to_pe[r]};
        end
      end else begin: direct
        assign sink_ready[P]=tx_ready[P];
        assign tx_valid[P]=present;
        assign tx_last[P]=final_byte;
        assign tx_data[8*P+:8]=to_pe[r];
      end
    end
  end
endmodule
`default_nettype wire

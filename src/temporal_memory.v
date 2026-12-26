`default_nettype none
// Two logical streams of the same direction share two island-local engines.
// A grant reserves one whole contiguous segment. Only descriptors and
// ready/valid bytes cross the island boundary, never word-by-word SRAM requests.
module temporal_segments(
  input wire clk, rst_n,
  input wire [1:0] start, input wire [21:0] base, length,
  output reg [1:0] active, done, error,
  output wire [1:0] launch, output wire [19:0] row, output wire [21:0] size,
  input wire [1:0] finished, output wire [3:0] connect
);
  reg [10:0] cursor [0:1], remaining [0:1];
  reg [1:0] occupied, owner, prefer;
  wire [1:0] selected;
  wire [10:0] chunk [0:1];
  for (genvar b=0;b<2;b=b+1) begin: island
    wire a=active[0] && cursor[0][10]==b;
    wire z=active[1] && cursor[1][10]==b;
    wire choose=z && (!a || prefer[b]);
    assign selected[b]=choose;
    assign launch[b]=!occupied[b] && (a || z);
    assign row[10*b+:10]=cursor[choose][9:0];
    assign size[11*b+:11]=chunk[choose];
    assign connect[2*b+:2]=occupied[b] ? (owner[b] ? 2'b10 : 2'b01) : 2'b00;
    always @(posedge clk) begin
      if (!rst_n) begin
        occupied[b]<=0; owner[b]<=0; prefer[b]<=b!=0;
      end else if (launch[b]) begin
        occupied[b]<=1; owner[b]<=selected[b]; prefer[b]<=!selected[b];
      end else if (finished[b]) occupied[b]<=0;
    end
  end
  for (genvar i=0;i<2;i=i+1) begin: stream
    wire [10:0] origin=base[11*i+:11], count=length[11*i+:11];
    wire [10:0] room=11'd1024-{1'b0,cursor[i][9:0]};
    assign chunk[i]=remaining[i]<room ? remaining[i] : room;
    wire retired=(connect[i] && finished[0]) || (connect[2+i] && finished[1]);
    always @(posedge clk) begin
      done[i]<=0;
      if (!rst_n) begin
        active[i]<=0; error[i]<=0; cursor[i]<=0; remaining[i]<=0;
      end else if (start[i] && !active[i]) begin
        if (count==0 || {1'b0,origin}+{1'b0,count}>12'd2048) begin
          error[i]<=1; done[i]<=1;
        end else begin
          active[i]<=1; error[i]<=0; cursor[i]<=origin; remaining[i]<=count;
        end
      end else if (retired) begin
        if (chunk[i]==remaining[i]) begin
          active[i]<=0; done[i]<=1;
        end else begin
          cursor[i]<=11'd1024;
          remaining[i]<=remaining[i]-chunk[i];
        end
      end
    end
  end
endmodule

module temporal_memory(
  input wire clk, rst_n,
  input wire host_req, host_we, input wire [10:0] host_addr, input wire [7:0] host_wdata,
  output wire host_ready, host_rvalid, output wire [7:0] host_rdata,
  input wire [1:0] rd_start, wr_start,
  input wire [21:0] rd_base, rd_length, wr_base, wr_length,
  output wire [1:0] rd_active, rd_done, rd_error, wr_active, wr_done, wr_error,
  output wire [1:0] rd_valid, rd_last, input wire [1:0] rd_ready, output wire [15:0] rd_data,
  input wire [1:0] wr_valid, output wire [1:0] wr_ready, input wire [15:0] wr_data,
  input wire page_valid, input wire [8:0] page_offset, input wire [7:0] page_data,
  output wire page_ready,
  output wire [21:0] wr_count
);
  wire [1:0] read_go, write_go, read_end, write_end;
  wire [19:0] read_row, write_row;
  wire [21:0] read_size, write_size;
  wire [3:0] rlink, wlink;
  temporal_segments reads(.clk(clk),.rst_n(rst_n),.start(rd_start),.base(rd_base),
    .length(rd_length),.active(rd_active),.done(rd_done),.error(rd_error),
    .launch(read_go),.row(read_row),.size(read_size),.finished(read_end),.connect(rlink));
  temporal_segments writes(.clk(clk),.rst_n(rst_n),.start(wr_start),.base(wr_base),
    .length(wr_length),.active(wr_active),.done(wr_done),.error(wr_error),
    .launch(write_go),.row(write_row),.size(write_size),.finished(write_end),.connect(wlink));
  wire [1:0] host_grant, host_return, available, space, stored;
  wire [7:0] read_byte [0:1], bank_data [0:1];
  assign host_ready=|host_grant;
  assign host_rvalid=|host_return;
  assign host_rdata=host_return[1] ? bank_data[1] : bank_data[0];
  for (genvar i=0;i<2;i=i+1) begin: endpoint
    assign rd_valid[i]=(rlink[i] && available[0]) || (rlink[2+i] && available[1]);
    assign rd_data[8*i+:8]=rlink[2+i] ? read_byte[1] : read_byte[0];
    assign wr_ready[i]=(wlink[i] && space[0]) || (wlink[2+i] && space[1]);
    reg [10:0] left, written;
    assign wr_count[11*i+:11]=written;
    assign rd_last[i]=rd_valid[i] && left==1;
    always @(posedge clk) begin
      if (!rst_n) left<=0;
      else if (rd_start[i] && !rd_active[i]) left<=rd_length[11*i+:11];
      else if (rd_valid[i] && rd_ready[i]) left<=left-1'b1;
      if (!rst_n || (wr_start[i] && !wr_active[i])) written<=0;
      else if ((wlink[i] && stored[0]) || (wlink[2+i] && stored[1])) written<=written+1'b1;
    end
  end
  for (genvar b=0;b<2;b=b+1) begin: island
    wire [2:0] grant, valid;
    wire read_req, write_req;
    wire [10:0] read_addr, write_addr;
    wire [7:0] write_byte;
    wire take=|(rd_ready & rlink[2*b+:2]);
    wire offer=|(wr_valid & wlink[2*b+:2]);
    wire [7:0] incoming=wlink[2*b+1] ? wr_data[15:8] : wr_data[7:0];
    stream_reader #(.DEPTH(2)) reader(.clk(clk),.rst_n(rst_n),.enable(1'b1),
      .start(read_go[b]),.base({1'b0,read_row[10*b+:10]}),.length(read_size[11*b+:11]),
      .req(read_req),.ready(grant[1]),.addr(read_addr),.rvalid(valid[1]),.rdata(bank_data[b]),
      .valid(available[b]),.consume(take),.data(read_byte[b]),.active(),.done(read_end[b]),
      .error(),.queued(),.outstanding());
    stream_writer #(.DEPTH(2)) writer(.clk(clk),.rst_n(rst_n),.enable(1'b1),
      .start(write_go[b]),.base({1'b0,write_row[10*b+:10]}),.length(write_size[11*b+:11]),
      .valid(offer),.accept_ready(space[b]),.data(incoming),.req(write_req),.ready(grant[2]),
      .addr(write_addr),.wdata(write_byte),.active(),.done(write_end[b]),.error(),.queued());
    // Page offsets are generated by the secondary island's local page engine.
    // A page write may use only an idle writer slot.
    wire page=b==1 && page_valid && !write_req;
    if (b==1) assign page_ready=page && grant[2];
    wire [9:0] write_row_local=page ? {1'b1,page_offset} : write_addr[9:0];
    stream_bank #(.CLIENTS(3)) bank(.clk(clk),.rst_n(rst_n),.enable(1'b1),
      .req({write_req || page,read_req,host_req && host_addr[10]==b}),.we({2'b10,host_we}),
      .addr({write_row_local,read_addr[9:0],host_addr[9:0]}),
      .wdata({page ? page_data : write_byte,8'b0,host_wdata}),.ready(grant),.rvalid(valid),.rdata(bank_data[b]));
    assign stored[b]=grant[2] && !page;
    assign host_grant[b]=grant[0];
    assign host_return[b]=valid[0];
  end
endmodule
`default_nettype wire

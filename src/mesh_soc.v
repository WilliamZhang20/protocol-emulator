`default_nettype none
// exp/switch-grid: the switch grid is this branch's fabric; define
// WINDOW_FABRIC for the window fabric (exp/edge-io-c) instead.
`ifndef WINDOW_FABRIC
`define SWITCH_GRID
`endif
// =============================================================================
// mesh_soc: the mesh with its SRAM streams.
//
// The word network's reader and writer ports are stream engines
// (grid_stream_tiles.v) on the two-bank stream memory (stream_memory.v),
// where the host, the reader and the writer share each single-port bank
// round-robin.
//
// Host port:
//   memory   host_req/we/addr/wdata -> host_ready, host_rvalid/rdata.
//            Address bit 10 selects the bank. Changing banks disarms the
//            memory for one clock while its route is rewritten; the request
//            waits until the route matches.
//   streams  rd_start sends [rd_base, +rd_length) through the reader
//            (rd_active, rd_done). wr_start opens a receive region for the
//            writer (wr_active, wr_done when full); wr_count is the number
//            of bytes written so far.
//   packets  A received byte tagged end-of-packet (word bit 8) queues a
//            descriptor {err: bit 9 of any of its bytes, end: bytes accepted
//            so far}. Up to four are queued (a fifth sets pk_overflow); the
//            oldest shows on pk_end/pk_err and pk_pop removes it. wr_start
//            clears the queue. The reader tags the last byte of each region
//            end-of-packet, so one region is one packet out.
// mesh_hold holds only the mesh in reset (the host writes the configuration
// meanwhile; releasing it loads the PEs).
// =============================================================================
module mesh_soc (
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
  output reg           pk_overflow,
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
  // Word-network endpoints of the mesh.
  wire [15:0] m_rd_data, m_wr_data;
  wire        m_rd_valid, m_rd_ready, m_wr_valid, m_wr_ready;

  wire [8:0] m_rd2_data;
  wire [7:0] m_wr2_data;
  wire m_rd2_valid, m_rd2_ready, m_wr2_valid, m_wr2_ready;
  wire replay_enable, replay_retry, replay_commit;

  wire page_mode;
  wire [8:0] page_offset;
  reg page_armed;
  mesh fabric(.page_mode(page_mode), .page_armed(page_armed),
              .page_counts(page_counts), .page_offset(page_offset),
    .replay_enable(replay_enable), .replay_retry(replay_retry), .replay_commit(replay_commit),
    .clk(clk), .rst_n(rst_n && !mesh_hold), .run_req(run_req), .host_ev(host_ev),
    .seen(seen), .seen_clear(seen_clear),
    .param_we(param_we), .param_cell(param_cell), .param_addr(param_addr), .param_data(param_data),
    .cfg_strobe(cfg_strobe), .cfg_addr(cfg_addr), .cfg_data(cfg_data), .cfg_rn(cfg_rn),
    .cfg_top(cfg_top), .pins(pins), .pad_oe(pad_oe), .pad_out(pad_out), .ready(ready),
    .rd_data(m_rd_data), .rd_valid(m_rd_valid), .rd_ready(m_rd_ready),
    .wr_data(m_wr_data), .wr_valid(m_wr_valid), .wr_ready(m_wr_ready),
    .rd2_data(m_rd2_data), .rd2_valid(m_rd2_valid), .rd2_ready(m_rd2_ready),
    .wr2_data(m_wr2_data), .wr2_valid(m_wr2_valid), .wr2_ready(m_wr2_ready),
    .host_valid(host_valid), .host_byte(host_byte), .held_full(held_full),
    .rx_pop(rx_pop), .rx_full(rx_full), .rx_over(rx_over), .rx_hold(rx_hold));

  // Host bank route, rewritten while the memory is disarmed for one clock.
  // (The reader and writer stay enabled: a stream request during the
  // disarm simply waits for its grant.)
  reg host_bank, mem_off;
  always @(posedge clk)
    if (!rst_n) begin
      host_bank <= 1'b0;
      mem_off   <= 1'b1;
    end else if (host_addr[10] != host_bank && host_req) begin
      host_bank <= host_addr[10];
      mem_off   <= 1'b1;
    end else
      mem_off <= 1'b0;

  // Memory ports: host, reader, writer, reader 2, writer 2.
  wire [4:0]  m_ready, m_rvalid;
  wire [39:0] m_rdata;

  // Reader: SRAM -> word network.
  wire        rd_req, rd_err, rd_valid;
  wire [10:0] rd_addr;
  wire [7:0]  rd_byte;
  wire [1:0]  rd_queued, rd_outstanding;
  // the register slice below (reader -> word network)
  reg [8:0] sk_buf0, sk_buf1;          // two entries
  reg       sk_wp, sk_rp;               // write and read pointers
  reg [1:0] sk_count;                   // entries held (0-2)
  wire      sk_full = sk_count[1];
  wire      rd_push = rd_valid && !sk_full;   // the reader's consume
  // Replay uses the existing SRAM region. The host must keep its writer
  // buffers disjoint from that region until the packet is acknowledged.
  wire reader_busy, reader_done;
  reg reserved;
  wire launch = rd_start || (replay_retry && reserved && !reader_busy && !sk_valid);
  always @(posedge clk)
    if (!rst_n || mesh_hold || replay_commit) reserved <= 0;
    else if (replay_enable && rd_start) reserved <= 1;
    else if (rd_err) reserved <= 0;
  assign rd_locked = reserved;
  assign rd_active = reader_busy || reserved;
  assign rd_done = replay_enable ? replay_commit : reader_done;
  stream_reader #(.DEPTH(2)) reader(
    .clk(clk), .rst_n(rst_n), .enable(1'b1), .start(launch), .base(rd_base), .length(rd_length),
    .req(rd_req), .ready(m_ready[1]), .addr(rd_addr), .rvalid(m_rvalid[1]), .rdata(m_rdata[15:8]),
    .valid(rd_valid), .consume(rd_push), .data(rd_byte),
    .active(reader_busy), .done(reader_done), .error(rd_err), .queued(rd_queued), .outstanding(rd_outstanding));
  // The last byte of a region goes out tagged end-of-packet (bit 8).
  reg [10:0] rd_left;
  always @(posedge clk)
    if (!rst_n)                       rd_left <= 11'd0;
    else if (launch)                  rd_left <= rd_length;
    else if (rd_push && rd_left != 0) rd_left <= rd_left - 11'd1;

  // Register slice between the reader and the word network: a two-entry
  // FIFO, so the word network sees the reader's bytes from flops
  // (m_rd_valid, m_rd_data) and the reader's consume is a flop's output
  // (!sk_full), at one byte per clock. Without it the reader's state ran
  // through the word port's `avail` local and a shifter's handshake back
  // into the reader in one cycle (7cda0c3: -1.86 ns at the slow corner).
  // The first byte of a region reaches the network a clock later; the
  // reader prefetches, so a stream's later bytes are not delayed.
  //
  // The word network's take (m_rd_ready) can be a long configured path
  // (an actor output through a window switch and a shifter's handshake);
  // a pop therefore moves only the read pointer and the count. The data
  // registers are written on a push alone, so no data bit waits for the
  // take (exp/edge-io-c 18cbe4b: -0.49 ns at the slow corner on the
  // earlier output-slot/skid-slot form, whose 18 data flops all did).
  wire       sk_valid = sk_count != 2'd0;
  wire       sk_pop   = sk_valid && m_rd_ready;
  wire [8:0] rd_word  = {rd_left == 11'd1, rd_byte};

  // Run 49153573932 missed fast-corner hold by 19 ps on the short
  // sk_count[1] feedback path. Delay only that flop's D input, leaving
  // the full flag and the reader's combinational consume path untouched.
  wire [1:0] sk_next = !rst_n ? 2'd0 :
                       sk_count + {1'b0, rd_push} - {1'b0, sk_pop};
  wire sk_next_full;
`ifdef SYNTHESIS
  (* keep *) sg13cmos5l_dlygate4sd3_1 sk_full_hold(.A(sk_next[1]), .X(sk_next_full));
`else
  assign sk_next_full = sk_next[1];
`endif
  always @(posedge clk) sk_count <= {sk_next_full, sk_next[0]};

  always @(posedge clk)
    if (!rst_n) begin
      sk_wp    <= 1'b0;
      sk_rp    <= 1'b0;
      sk_buf0  <= 9'd0;
      sk_buf1  <= 9'd0;
    end else begin
      if (rd_push) begin
        if (sk_wp) sk_buf1 <= rd_word;
        else       sk_buf0 <= rd_word;
        sk_wp <= !sk_wp;
      end
      if (sk_pop) sk_rp <= !sk_rp;
    end
  assign m_rd_valid = sk_valid;
  assign m_rd_data  = {7'd0, sk_rp ? sk_buf1 : sk_buf0};

  // Writer: word network -> SRAM.
  wire        wr_req, wr_err;
  wire [10:0] wr_addr;
  wire [7:0]  wr_byte;
  wire [1:0]  wr_queued;
  stream_writer #(.DEPTH(2)) writer(
    .clk(clk), .rst_n(rst_n), .enable(1'b1), .start(wr_start), .base(wr_base), .length(wr_length),
    .valid(m_wr_valid), .accept_ready(m_wr_ready), .data(m_wr_data[7:0]),
    .req(wr_req), .ready(m_ready[2]), .addr(wr_addr), .wdata(wr_byte),
    .active(wr_active), .done(wr_done), .error(wr_err), .queued(wr_queued));

  wire rd2_req, wr2_req;
  wire [10:0] rd2_addr, wr2_addr;
  wire [7:0] rd2_byte, wr2_byte;
  wire [1:0] rd2_queued, rd2_outstanding;
  wire rd2_take = m_rd2_valid && m_rd2_ready;
  // Both page writers share the existing secondary memory client.
  // Arming requires an exact reservation of the upper 512 bytes.
  wire linear_req, linear_ready, linear_active, linear_done;
  wire [10:0] linear_addr;
  wire [7:0] linear_byte;
  wire pages_full = page_counts[8] && page_counts[17];
  always @(posedge clk) begin
    if (!rst_n || mesh_hold || !page_mode) page_armed <= 0;
    else if (wr2_start && !page_armed)
      page_armed <= wr2_base == 11'd1536 && wr2_length == 11'd512;
  end
  assign m_wr2_ready = page_mode ? page_armed && m_ready[4] : linear_ready;
  assign wr2_req = page_mode ? page_armed && !mesh_hold && m_wr2_valid : linear_req;
  assign wr2_addr = page_mode ? {2'b11,page_offset} : linear_addr;
  assign wr2_byte = page_mode ? m_wr2_data : linear_byte;
  assign wr2_active = page_mode ? page_armed && !pages_full : linear_active;
  assign wr2_done = page_mode ? page_armed && pages_full : linear_done;

  reg [10:0] written2;
  always @(posedge clk) begin
    if (!rst_n || (wr2_start && !wr2_active)) written2 <= 0;
    else if (wr2_req && m_ready[4]) written2 <= written2 + 1'b1;
  end
  // With one queued byte and no pending return the two-entry reader
  // always has credit, even at a bank boundary. It requests another
  // byte iff the region continues. Only valid beats carry an end tag.
  wire rd2_last = m_rd2_valid && rd2_queued == 1 && rd2_outstanding == 0 && !rd2_req;
  assign m_rd2_data = {rd2_last, rd2_byte};
  assign wr2_count = page_mode ? {2'b0,page_counts[8:0]} + {2'b0,page_counts[17:9]} : written2;

  stream_reader #(.DEPTH(2)) reader2(
    .clk(clk), .rst_n(rst_n), .enable(1'b1), .start(rd2_start), .base(rd2_base), .length(rd2_length),
    .req(rd2_req), .ready(m_ready[3]), .addr(rd2_addr), .rvalid(m_rvalid[3]), .rdata(m_rdata[31:24]),
    .valid(m_rd2_valid), .consume(rd2_take), .data(rd2_byte),
    .active(rd2_active), .done(rd2_done), .error(), .queued(rd2_queued), .outstanding(rd2_outstanding));
  stream_writer #(.DEPTH(2)) writer2(
    .clk(clk), .rst_n(rst_n), .enable(1'b1), .start(wr2_start && !page_mode), .base(wr2_base), .length(wr2_length),
    .valid(m_wr2_valid && !page_mode), .accept_ready(linear_ready), .data(m_wr2_data),
    .req(linear_req), .ready(m_ready[4] && !page_mode), .addr(linear_addr), .wdata(linear_byte),
    .active(linear_active), .done(linear_done), .error(), .queued());

  stream_memory #(.CLIENTS(5)) memory(
    .clk(clk), .rst_n(rst_n), .enable(!mem_off), .cfg_we(mem_off),
    .cfg_routes({host_bank, host_bank, host_bank}), .stream_banks({wr2_addr[10], rd2_addr[10], wr_addr[10], rd_addr[10]}),
    .req({wr2_req, rd2_req, wr_req, rd_req, host_req && !mem_off && host_addr[10] == host_bank}),
    .we({1'b1, 1'b0, 1'b1, 1'b0, host_we}),
    .addr({wr2_addr[9:0], rd2_addr[9:0], wr_addr[9:0], rd_addr[9:0], host_addr[9:0]}),
    .wdata({wr2_byte, 8'b0, wr_byte, 8'b0, host_wdata}),
    .ready(m_ready), .rvalid(m_rvalid), .rdata(m_rdata));
  assign host_ready  = m_ready[0];
  assign host_rvalid = m_rvalid[0];
  assign host_rdata  = m_rdata[7:0];

  // Bytes written so far into the open receive region.
  reg [10:0] written;
  always @(posedge clk)
    if (!rst_n || wr_start)        written <= 11'd0;
    else if (wr_req && m_ready[2]) written <= written + 11'd1;
  assign wr_count = written;

  // Packet descriptors: {err, end} in a four-entry queue.
  // A start while busy resets packet accounting but leaves the writer
  // running. Exclude bytes already queued just after that edge. Subsequent
  // accepts equal grants plus the change in FIFO occupancy, modulo 2048.
  reg [1:0] pk_initial;
  wire grant = wr_req && m_ready[2];
  reg        pk_bad;
  // The registered host head is slot zero of the four-entry FIFO.
  reg [35:0] pk_q;
  reg [2:0]  pk_n;
  reg [11:0] pk_head;          // the oldest entry, 0 while the queue is empty
  wire accept = m_wr_valid && m_wr_ready;
  wire pk_in  = accept && m_wr_data[8] && pk_n != 3'd4;
  wire pk_out = pk_pop && pk_n != 3'd0;
  // The head is a register holding next cycle's head, so the host's read
  // mux sees flop outputs, not the count decode (a decode of pk_n gating 12
  // read bits was a slow-corner slew violation, 47d4602).
  wire [2:0] delta = {1'b0, wr_queued} + 3'd1 - {1'b0, pk_initial};
  wire [10:0] packet_end = written + {{8{delta[2]}}, delta};
  wire [11:0] pk_new = {pk_bad || m_wr_data[9], packet_end};
  wire [2:0]  pk_n_nx  = pk_n + {2'b0, pk_in} - {2'b0, pk_out};
  wire [2:0] pk_kept = pk_n - {2'b0, pk_out};
  always @(posedge clk)
    if (!rst_n || wr_start) begin
      pk_initial  <= !rst_n ? 2'd0 : wr_queued + {1'b0, accept} - {1'b0, grant};
      pk_bad      <= 1'b0;
      pk_n        <= 3'd0;
      pk_head     <= 12'd0;
      pk_overflow <= 1'b0;
    end else begin
      if (accept) begin
        pk_bad   <= m_wr_data[8] ? 1'b0 : pk_bad || m_wr_data[9];
      end
      if (pk_in && pk_kept == 0) pk_head <= pk_new;
      else if (pk_out) pk_head <= pk_n == 1 ? 12'd0 : pk_q[11:0];
      if (pk_in && pk_kept == 1) pk_q[11:0] <= pk_new;
      else if (pk_out) pk_q[11:0] <= pk_q[23:12];
      if (pk_in && pk_kept == 2) pk_q[23:12] <= pk_new;
      else if (pk_out) pk_q[23:12] <= pk_q[35:24];
      if (pk_in && pk_kept == 3) pk_q[35:24] <= pk_new;
      if (accept && m_wr_data[8] && pk_n == 3'd4 && !pk_out) pk_overflow <= 1'b1;
      pk_n    <= pk_n_nx;
    end
  assign pk_count = pk_n;
  assign pk_end = pk_head[10:0];
  assign pk_err = pk_head[11];
endmodule
`default_nettype wire

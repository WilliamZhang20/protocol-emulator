`default_nettype none
// =============================================================================
// host_interface: the host side of the chip. The link is the chip's 12 host
// pins: `data` (stable while `strobe` is high), `op`, and
// `strobe`, synchronized here; a command is a strobe rise.
//
// Commands (op):
//   0  address[7:0]  <= data
//   1  address[15:8] <= data
//   2  write data at address; address + 1
//   3  read at address into read_data (the chip's uo pins); address + 1
//   4  host events: data[3:0] for one clock (the mesh's host_ev)
//   5  clear the sticky flags (seen)
//   6  nibble: data[3:0] is the high nibble of the next command's data,
//      and the read view (below) shows read_data[7:4]
//   7  bit-bang: data = {mask[3:0], value[3:0]}. Each host-claimed pad
//      k = 0-3 (BB_OE[k]) whose mask bit is set takes value[k]; mask 0
//      means all four. In the same command read_data takes the chip's
//      eight pads as they are now (synchronized, pad k on bit k), so one
//      strobe both sets and samples. In nibble mode the mask is the high
//      nibble (a command 6 before it), so one strobe sets all claimed pads
//      0-3 and the read view shows pads 0-3 (a command 6 then shows 4-7).
//
// Host bit-banging (R2): a pad the host claims (BB_OE) is driven from
// BB_VAL, push-pull or open drain (BB_OD), and whatever the mesh would
// drive on it is ignored; the mesh still reads it. Pads the host does not
// claim stay with the mesh, unchanged and with no added clock of delay.
//
// Nibble mode (CTRL[3], default off): the host link uses data[3:0] only,
// and the chip's ui[7:4] and uo[7:4] become protocol pins (project.v,
// split pads 4-7). A command's data is {high nibble, data[3:0]}, the high
// nibble 0 unless a command 6 set it; every command but 6 clears it and
// returns the read view to read_data[3:0]. So a data byte of 16 or more
// takes two strobes (6, then the command), and reading a byte takes a
// command 3 (low half on uo[3:0]) and a command 6 with data 0 (high half).
// With CTRL[3] clear the link is the full byte, as without nibble mode.
// A command that arrives while an SRAM access or a configuration write is
// in flight waits for it (one is held); the host leaves a few clocks
// between strobes anyway.
//
// Address map:
//   0x0000-0x07FF  SRAM (bit 10 selects the bank), through mesh_soc's
//                  host port
//   0x1000-0x13FF  configuration bytes (config_store: byte b = vector bits
//                  [8b, 8b+8)); written only while the mesh is held; read 0
//   0x2000-       control registers:
//     00 CTRL      [0] run [1] hold (reset 1) [3] nibble mode (reset 0);
//                  writing [2]=1 invalidates and arms GRID12 or clears the legacy
//                  configuration, only in a write that also sets [1] (the
//                  mesh stays held: what the latches feed is quiescent, as
//                  for configuration writes). The mesh runs while
//                  run && !hold.
//     01 STATUS    [7] ready (configuration loaded) [6] reader active
//                  [5] reader done (since its start) [4] writer active
//                  [3] writer done (since its start)
//     02/03 reader base [7:0]/[10:8]  04/05 reader length; write 06: start
//     08/09 writer base               0A/0B writer length; write 0C: start
//     0D/0E bytes written so far [7:0]/[10:8] (read)
//     07 packets (read): [2:0] descriptors queued, [6] overflow, [7] the
//        oldest's error bit; write: remove the oldest
//     1E/1F the oldest packet's end in the region [7:0]/[10:8] (read)
//     10-17 sticky flags seen[8k +: 8] (read), 4 per cell; 26 seen[71:64]:
//        the edge io units' (cells 15 and 16 in flag numbering)
//     18 parameter cell, 19 parameter register, 1A/1B parameter value;
//        writing 1B writes the parameter (mesh param port) a clock later
//     1C write: host events data[3:0]   1D write: clear the sticky flags
//     20/21 holding registers full (read), one bit per cell: a host-fed
//        stream writes its next byte (parameter register 7) when clear
//     22/23 receive registers full (read), one bit per cell: a byte from a
//        shifter outside the word network waits there
//     24/25 receive overrun (read): a byte came while the register was full
//        (dropped); cleared when the mesh stops
//     28 BB_OE   pads the host claims, bit k = pad k (reset 0: the mesh's)
//     29 BB_OD   claimed pad k is open drain (1: driven low for 0,
//                released for 1) or push-pull (0)
//     2A BB_VAL  claimed pads' values (pads 4-7 are set only here)
//     2B PINS    (read) the eight pads now, synchronized
//     30+c  cell c's received byte (read); the read empties the register
// =============================================================================
// Second DMA pair control offsets: 40/41 TX base, 42/43 TX length,
// 44 TX start, 45 status (same stream bits as 01), 48/49 RX base,
// 4A/4B RX length, 4C RX start, 4D/4E RX byte count.
// 50/51, 52/53 committed counts for two independent secondary RX pages.
module host_interface (
  input  wire         clk,
  input  wire         rst_n,
  // host pins
  input  wire [7:0]   data,
  input  wire [2:0]   op,
  input  wire         strobe,
  output reg  [7:0]   read_data,
  output reg          narrow,           // nibble mode (CTRL[3])
  output wire [3:0]   read_nibble,      // the read view in nibble mode
  // host bit-banging: the pads as they are, and the host's claim on them
  input  wire [7:0]   pins,
  output reg  [7:0]   bb_oe,
  output reg  [7:0]   bb_od,
  output reg  [7:0]   bb_val,
  // SRAM, through mesh_soc's host port (mem_ready is combinational)
  output reg          mem_req,
  output reg          mem_we,
  output reg  [10:0]  mem_addr,
  output reg  [7:0]   mem_wdata,
  input  wire         mem_ready,
  input  wire         mem_rvalid,
  input  wire [7:0]   mem_rdata,
  // configuration store
  output wire         cfg_we,
  output wire [10:0]  cfg_addr,
  output wire [7:0]   cfg_data,
  output wire         cfg_clear,
  input  wire         cfg_busy,       // a configuration write still settling
  // mesh control
  output wire         mesh_hold,
  output wire         run_req,
  input  wire         ready,
  // stream reader
  output wire         rd_start,
  output reg  [10:0]  rd_base,
  output reg  [10:0]  rd_length,
  input  wire         rd_active, rd_locked,
  input  wire         rd_done,
  // stream writer and its packet descriptors
  output wire         wr_start,
  output reg  [10:0]  wr_base,
  output reg  [10:0]  wr_length,
  input  wire         wr_active,
  input  wire         wr_done,
  input  wire [10:0]  wr_count,
  output wire          rd2_start, wr2_start,
  output reg  [10:0]  rd2_base, rd2_length, wr2_base, wr2_length,
  input  wire          rd2_active, rd2_done, wr2_active, wr2_done,
  input  wire [17:0]   page_counts,
  input  wire [10:0]   wr2_count,

  input  wire [2:0]   pk_count,
  input  wire [10:0]  pk_end,
  input  wire         pk_err,
  input  wire         pk_overflow,
  output wire         pk_pop,
  // events, flags and per-cell registers
  output wire [3:0]   host_ev,
  input  wire [71:0]  seen,
  output wire         seen_clear,
  input  wire [14:0]  held_full,
  input  wire [14:0]  rx_full,
  input  wire [14:0]  rx_over,
  input  wire [119:0] rx_hold,
  output wire [14:0]  rx_pop,
  // parameter port
  output reg          param_we,
  output reg  [3:0]   param_cell,
  output reg  [2:0]   param_addr,
  output reg  [15:0]  param_data
);
  localparam CELLS = 15;

  // ---- command decode -------------------------------------------------------
  reg  s1, s2, s_prev;                  // strobe synchroniser
  wire command = s2 && !s_prev;

  reg        pend;                      // one command held while busy
  reg  [2:0] p_op;
  reg  [7:0] p_data;
  reg        mem_wait;                  // a read granted, its data next clock
  wire busy   = mem_req || mem_wait || cfg_busy;
  wire go     = !busy && (pend || command);
  reg  [3:0] hi;                        // nibble mode: the next command's high nibble
  reg        view_hi;                   // nibble mode: uo[3:0] shows read_data[7:4]
  wire [7:0] in_data = narrow ? {hi, data[3:0]} : data;
  wire [2:0] c_op   = pend ? p_op   : op;
  wire [7:0] c_data = pend ? p_data : in_data;
  assign read_nibble = view_hi ? read_data[7:4] : read_data[3:0];

  reg  [15:0] addr;
  reg         run, hold, rd_done_s, wr_done_s;
  wire [3:0]  region = addr[15:12];
  wire [7:0]  reg_a  = addr[7:0];
  wire wr     = go && c_op == 3'd2;
  wire rd     = go && c_op == 3'd3;
  wire ctl_wr = wr && region == 4'd2;

`ifdef GRID12
  // The auto-incrementing host cursor serializes the entire image. A
  // successful last write is still held through store.strobe_ff and settle.
  reg [1:0] load_state;
  wire [1:0] load_next;
  grid12_loader loader(.state(load_state), .address(addr), .command(c_op),
    .go(go), .held(hold), .clear(cfg_clear), .rst_n(rst_n), .result({cfg_we,load_next}));
  always @(posedge clk) load_state <= load_next;
  wire image_valid = &load_state;
`else
  wire image_valid = 1'b1;
  assign cfg_we     = wr && region == 4'd1 && hold;
`endif
  assign cfg_addr   = addr[10:0];
  assign cfg_data   = c_data;
  assign cfg_clear  = ctl_wr && reg_a == 8'h00 && c_data[2] && c_data[1];
  assign mesh_hold  = hold || !image_valid;
  assign run_req    = run && !mesh_hold;
  assign rd_start   = !rd_locked && ctl_wr && reg_a == 8'h06;
  assign wr_start   = ctl_wr && reg_a == 8'h0C;
  reg rd2_done_s, wr2_done_s;
  assign rd2_start = ctl_wr && reg_a == 8'h44;
  assign wr2_start = ctl_wr && reg_a == 8'h4C;
  always @(posedge clk) begin
    if (!rst_n) begin
      rd2_base <= 0; rd2_length <= 0; rd2_done_s <= 0;
      wr2_base <= 0; wr2_length <= 0; wr2_done_s <= 0;
    end else begin
      if (rd2_done) rd2_done_s <= 1;
      if (wr2_done) wr2_done_s <= 1;
      if (ctl_wr) case (reg_a)
        8'h40: rd2_base[7:0] <= c_data;
        8'h41: rd2_base[10:8] <= c_data[2:0];
        8'h42: rd2_length[7:0] <= c_data;
        8'h43: rd2_length[10:8] <= c_data[2:0];
        8'h44: rd2_done_s <= 0;
        8'h48: wr2_base[7:0] <= c_data;
        8'h49: wr2_base[10:8] <= c_data[2:0];
        8'h4A: wr2_length[7:0] <= c_data;
        8'h4B: wr2_length[10:8] <= c_data[2:0];
        8'h4C: wr2_done_s <= 0;
        default: begin end
      endcase
    end
  end
  assign pk_pop     = ctl_wr && reg_a == 8'h07;
  assign host_ev    = (go && c_op == 3'd4)      ? c_data[3:0] :
                      (ctl_wr && reg_a == 8'h1C) ? c_data[3:0] : 4'd0;
  assign seen_clear = (go && c_op == 3'd5) || (ctl_wr && reg_a == 8'h1D);

  // 0x30 + cell: that cell's received byte; the read pops it.
  // One decode per byte drives both the read mux and the destructive read.
  wire [CELLS-1:0] rx_sel;
  integer r;
  reg [7:0] rx_byte;
  always @* begin
    rx_byte = 0;
    for (r = 0; r < CELLS; r = r + 1)
      rx_byte = rx_byte | ({8{rx_sel[r]}} & rx_hold[8*r +: 8]);
  end
  genvar gc;
  generate for (gc = 0; gc < CELLS; gc = gc + 1) begin : pop
    assign rx_sel[gc] = reg_a == (8'h30 + gc[7:0]);
    assign rx_pop[gc] = rd && region == 4'd2 && rx_sel[gc];
  end endgenerate

  // ---- control register reads -------------------------------------------------
  wire [71:0] seen72 = seen;
  wire [15:0] held16 = {1'b0, held_full};
  wire [15:0] rxf16  = {1'b0, rx_full};
  wire [15:0] rxo16  = {1'b0, rx_over};
  reg  [7:0]  ctl_q;
  reg  [7:0]  pin_s1, pin_s2;           // the pads, synchronized for the host
  wire [3:0]  bb_mask = c_data[7:4] == 4'd0 ? 4'hF : c_data[7:4];
  always @(*) begin
    case (reg_a)
      8'h00: ctl_q = {4'b0, narrow, 1'b0, hold, run};
      8'h01: ctl_q = {ready, rd_active, rd_done_s, wr_active, wr_done_s, 3'b0};
      8'h02: ctl_q = rd_base[7:0];
      8'h03: ctl_q = {5'b0, rd_base[10:8]};
      8'h04: ctl_q = rd_length[7:0];
      8'h05: ctl_q = {5'b0, rd_length[10:8]};
      8'h07: ctl_q = {pk_err, pk_overflow, 3'b0, pk_count};
      8'h08: ctl_q = wr_base[7:0];
      8'h09: ctl_q = {5'b0, wr_base[10:8]};
      8'h0A: ctl_q = wr_length[7:0];
      8'h0B: ctl_q = {5'b0, wr_length[10:8]};
      8'h0D: ctl_q = wr_count[7:0];
      8'h0E: ctl_q = {5'b0, wr_count[10:8]};
      8'h10: ctl_q = seen72[7:0];
      8'h11: ctl_q = seen72[15:8];
      8'h12: ctl_q = seen72[23:16];
      8'h13: ctl_q = seen72[31:24];
      8'h14: ctl_q = seen72[39:32];
      8'h15: ctl_q = seen72[47:40];
      8'h16: ctl_q = seen72[55:48];
      8'h17: ctl_q = seen72[63:56];
      8'h18: ctl_q = {4'b0, param_cell};
      8'h19: ctl_q = {5'b0, param_addr};
      8'h1A: ctl_q = param_data[7:0];
      8'h1B: ctl_q = param_data[15:8];
      8'h1E: ctl_q = pk_end[7:0];
      8'h1F: ctl_q = {5'b0, pk_end[10:8]};
      8'h20: ctl_q = held16[7:0];
      8'h21: ctl_q = held16[15:8];
      8'h22: ctl_q = rxf16[7:0];
      8'h23: ctl_q = rxf16[15:8];
      8'h24: ctl_q = rxo16[7:0];
      8'h26: ctl_q = seen72[71:64];
      8'h25: ctl_q = rxo16[15:8];
      8'h28: ctl_q = bb_oe;
      8'h29: ctl_q = bb_od;
      8'h2A: ctl_q = bb_val;
      8'h2B: ctl_q = pin_s2;
      8'h40: ctl_q = rd2_base[7:0];
      8'h41: ctl_q = {5'b0, rd2_base[10:8]};
      8'h42: ctl_q = rd2_length[7:0];
      8'h43: ctl_q = {5'b0, rd2_length[10:8]};
      8'h45: ctl_q = {1'b0, rd2_active, rd2_done_s, wr2_active, wr2_done_s, 3'b0};
      8'h48: ctl_q = wr2_base[7:0];
      8'h49: ctl_q = {5'b0, wr2_base[10:8]};
      8'h4A: ctl_q = wr2_length[7:0];
      8'h4B: ctl_q = {5'b0, wr2_length[10:8]};
      8'h4D: ctl_q = wr2_count[7:0];
      8'h4E: ctl_q = {5'b0, wr2_count[10:8]};

      8'h50: ctl_q = page_counts[7:0];
      8'h51: ctl_q = {7'b0,page_counts[8]};
      8'h52: ctl_q = page_counts[16:9];
      8'h53: ctl_q = {7'b0,page_counts[17]};
      default: ctl_q = rx_byte;
    endcase
  end

  // ---- state ------------------------------------------------------------------
  always @(posedge clk) begin
    if (!rst_n) begin
      s1         <= 0;
      s2         <= 0;
      s_prev     <= 0;
      pend       <= 0;
      p_op       <= 0;
      p_data     <= 0;
      mem_req    <= 0;
      mem_we     <= 0;
      mem_addr   <= 0;
      mem_wdata  <= 0;
      mem_wait   <= 0;
      addr       <= 0;
      read_data  <= 0;
      run        <= 0;
      hold       <= 1;
      narrow     <= 0;
      hi         <= 0;
      view_hi    <= 0;
      rd_done_s  <= 0;
      wr_done_s  <= 0;
      pin_s1     <= 8'hFF;
      pin_s2     <= 8'hFF;
      bb_oe      <= 0;
      bb_od      <= 0;
      bb_val     <= 8'hFF;
      rd_base    <= 0;
      rd_length  <= 0;
      wr_base    <= 0;
      wr_length  <= 0;
      param_cell <= 0;
      param_addr <= 0;
      param_data <= 0;
      param_we   <= 0;
    end else begin
      s1     <= strobe;
      s2     <= s1;
      s_prev <= s2;
      pin_s1 <= pins;
      pin_s2 <= pin_s1;
      // The clock after the parameter value's high byte lands.
      param_we <= ctl_wr && reg_a == 8'h1B;

      // SRAM: the access happens on the clock it is granted; read data
      // follows one clock later.
      if (mem_req && mem_ready) begin
        mem_req  <= 0;
        mem_wait <= !mem_we;
      end
      if (mem_wait && mem_rvalid) begin
        read_data <= mem_rdata;
        mem_wait  <= 0;
      end

      if (command && busy) begin
        pend   <= 1;
        p_op   <= op;
        p_data <= in_data;
      end else if (go)
        pend <= 0;

      if (rd_done) rd_done_s <= 1;
      if (wr_done) wr_done_s <= 1;

      // Reuse the memory payload flops for the staged configuration bus.
      // Both commands sample addr before incrementing. Busy prevents either
      // command from overwriting a stalled request or an open latch.
      if (cfg_we) begin
        mem_addr  <= cfg_addr;
        mem_wdata <= cfg_data;
      end
      if (go) begin
        hi      <= c_op == 3'd6 ? c_data[3:0] : 4'd0;
        view_hi <= c_op == 3'd6;
        case (c_op)
          3'd0: addr[7:0]  <= c_data;
          3'd1: addr[15:8] <= c_data;
          3'd2, 3'd3: begin
            addr <= addr + 16'd1;
            if (region == 4'd0) begin
              mem_req   <= 1;
              mem_we    <= c_op == 3'd2 && !(rd_locked && addr[10:0] >= rd_base &&
                           {1'b0,addr[10:0]} < {1'b0,rd_base} + {1'b0,rd_length});
              mem_addr  <= addr[10:0];
              mem_wdata <= c_data;
            end else if (c_op == 3'd3)
              read_data <= region == 4'd2 ? ctl_q : 8'd0;
          end
          3'd7: begin
            bb_val[3:0] <= (bb_val[3:0] & ~bb_mask) | (c_data[3:0] & bb_mask);
            read_data   <= pin_s2;
          end
          default: ;
        endcase
      end

      if (ctl_wr) begin
        case (reg_a)
          8'h00: begin
            run    <= c_data[0];
            hold   <= c_data[1];
            narrow <= c_data[3];
          end
          8'h02: if (!rd_locked) rd_base[7:0]     <= c_data;
          8'h03: if (!rd_locked) rd_base[10:8]    <= c_data[2:0];
          8'h04: if (!rd_locked) rd_length[7:0]   <= c_data;
          8'h05: if (!rd_locked) rd_length[10:8]  <= c_data[2:0];
          8'h06: if (!rd_locked) rd_done_s        <= 0;
          8'h08: wr_base[7:0]     <= c_data;
          8'h09: wr_base[10:8]    <= c_data[2:0];
          8'h0A: wr_length[7:0]   <= c_data;
          8'h0B: wr_length[10:8]  <= c_data[2:0];
          8'h0C: wr_done_s        <= 0;
          8'h18: param_cell       <= c_data[3:0];
          8'h19: param_addr       <= c_data[2:0];
          8'h1A: param_data[7:0]  <= c_data;
          8'h1B: param_data[15:8] <= c_data;
          8'h28: bb_oe            <= c_data;
          8'h29: bb_od            <= c_data;
          8'h2A: bb_val           <= c_data;
          default: ;
        endcase
      end
    end
  end
endmodule
`default_nettype wire

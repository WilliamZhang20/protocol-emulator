/* SPDX-License-Identifier: Apache-2.0 */
`default_nettype none
// uio[4:1] carries command and strobe. Protocol pads use uio[0,5,6,7].
// Nibble mode adds split inputs ui[7:4] and outputs uo[7:4].
module tt_um_protocol_emulator (
  input  wire [7:0] ui_in,
  output wire [7:0] uo_out,
  input  wire [7:0] uio_in,
  output wire [7:0] uio_out,
  output wire [7:0] uio_oe,
  input  wire       ena,
  input  wire       clk,
  input  wire       rst_n
);
  wire reset_n = rst_n && ena;

  // host link: the last read byte, and nibble mode (host_interface.v)
  wire         narrow;
  wire [7:0]   read_data;
  wire [3:0]   read_nibble;
  wire [7:0]   bb_oe, bb_od, bb_val;      // host bit-banging (host_interface.v)

  // host <-> SRAM
  wire        mem_req, mem_we, mem_ready, mem_rvalid;
  wire [10:0] mem_addr;
  wire [7:0]  mem_wdata, mem_rdata;
  // host <-> configuration store
  wire          cfg_we, cfg_clear, cfg_busy;
  wire [10:0]   cfg_addr;
  wire [7:0]    cfg_data;
  wire          cfg_strobe, cfg_rn;      // the store's staged write, to the tiles
  wire [10:0]   cfg_addr_q;
  wire [7:0]    cfg_data_q;
  wire [527:0]  cfg_top;
  // host <-> mesh
  wire          mesh_hold, run_req, ready;
  wire [17:0] page_counts;
  wire rd2_start, wr2_start, rd2_active, rd2_done, wr2_active, wr2_done;
  wire [10:0] rd2_base, rd2_length, wr2_base, wr2_length, wr2_count;
  wire          rd_start, rd_locked, rd_active, rd_done, wr_start, wr_active, wr_done;
  wire [10:0]   rd_base, rd_length, wr_base, wr_length, wr_count;
  wire [2:0]    pk_count;
  wire [10:0]   pk_end;
  wire          pk_err, pk_overflow, pk_pop;
  wire [3:0]    host_ev;
  wire [71:0]   seen;
  wire          seen_clear;
  wire [14:0]   held_full, rx_pop, rx_full, rx_over;
  wire [119:0]  rx_hold;
  wire          param_we;
  wire [3:0]    param_cell;
  wire [2:0]    param_addr;
  wire [15:0]   param_data;

  // Pads 0-3 on uio 0, 5, 6, 7.
  wire [7:0]   pins = {narrow ? ui_in[7:4] : 4'b1111, uio_in[7], uio_in[6], uio_in[5], uio_in[0]};

  wire [47:0] page_status;
  wire page_we, code_req, code_wait;
  wire [10:0] page_addr, code_addr;
  wire [7:0] page_data;
  host_interface host(
    .page_status(page_status),.page_we(page_we),.page_addr(page_addr),.page_data(page_data),
    .code_req(code_req),.code_addr(code_addr),.code_wait(code_wait),
    .clk(clk), .rst_n(reset_n),
    .data(ui_in), .op(uio_in[4:2]), .strobe(uio_in[1]), .read_data(read_data),
    .narrow(narrow), .read_nibble(read_nibble),
    .pins(pins), .bb_oe(bb_oe), .bb_od(bb_od), .bb_val(bb_val),
    .mem_req(mem_req), .mem_we(mem_we), .mem_addr(mem_addr), .mem_wdata(mem_wdata),
    .mem_ready(mem_ready), .mem_rvalid(mem_rvalid), .mem_rdata(mem_rdata),
    .cfg_we(cfg_we), .cfg_addr(cfg_addr), .cfg_data(cfg_data), .cfg_clear(cfg_clear), .cfg_busy(cfg_busy),
    .mesh_hold(mesh_hold), .run_req(run_req), .ready(ready),
    .rd_locked(rd_locked), .rd_start(rd_start), .rd_base(rd_base), .rd_length(rd_length), .rd_active(rd_active), .rd_done(rd_done),
    .wr_start(wr_start), .wr_base(wr_base), .wr_length(wr_length), .wr_active(wr_active), .wr_done(wr_done),
    .wr_count(wr_count),
    .rd2_start(rd2_start), .rd2_base(rd2_base), .rd2_length(rd2_length),
    .rd2_active(rd2_active), .rd2_done(rd2_done),
    .wr2_start(wr2_start), .wr2_base(wr2_base), .wr2_length(wr2_length),
    .wr2_active(wr2_active), .wr2_done(wr2_done), .wr2_count(wr2_count), .page_counts(page_counts),
    .pk_count(pk_count), .pk_end(pk_end), .pk_err(pk_err), .pk_overflow(pk_overflow), .pk_pop(pk_pop),
    .host_ev(host_ev), .seen(seen), .seen_clear(seen_clear), .held_full(held_full),
    .rx_full(rx_full), .rx_over(rx_over), .rx_hold(rx_hold), .rx_pop(rx_pop),
    .param_we(param_we), .param_cell(param_cell), .param_addr(param_addr), .param_data(param_data));

  // GRID12 overwrites every byte before execution. Tie off the compact
  // resettable latch cells locally instead of routing a fabric-wide clear.
  wire fabric_rn = 1'b1;
  config_store store(
    .clk(clk), .rst_n(reset_n), .clear(cfg_clear),
    .we(cfg_we || page_we), .addr(page_we ? page_addr : cfg_addr), .data(page_we ? page_data : cfg_data), .busy(cfg_busy),
    .strobe(cfg_strobe), .addr_q(cfg_addr_q), .data_q(cfg_data_q), .latch_rn(cfg_rn),
    .cfg_top(cfg_top));

  // A pad the host claims is driven from its value (push-pull, or open
  // drain: low for 0, released for 1); the others are the mesh's.
  wire [7:0]   pad_oe, pad_out;
  wire [7:0]   chip_oe  = (bb_oe & (~bb_od | ~bb_val)) | (~bb_oe & pad_oe);
  wire [7:0]   chip_out = (bb_oe & bb_val) | (~bb_oe & pad_out);
  wire [3:0]   split_out = ~chip_oe[7:4] | chip_out[7:4];
  wire [14:0]  host_valid;
  wire [119:0] host_byte;

  temporal_soc fabric(
    .clk(clk), .rst_n(reset_n), .run_req(run_req), .mesh_hold(mesh_hold), .host_ev(host_ev),
    .seen(seen), .seen_clear(seen_clear),
    .param_we(param_we), .param_cell(param_cell), .param_addr(param_addr), .param_data(param_data),
    .page_status(page_status),
    .cfg_strobe(cfg_strobe), .cfg_addr(cfg_addr_q), .cfg_data(cfg_data_q), .cfg_rn(fabric_rn),
    .cfg_top(cfg_top), .pins(pins), .pad_oe(pad_oe), .pad_out(pad_out), .ready(ready),
    .host_req(code_req || (mem_req && !code_wait)), .host_we(mem_we && !code_req),
    .host_addr(code_req ? code_addr : mem_addr), .host_wdata(mem_wdata),
    .host_ready(mem_ready), .host_rvalid(mem_rvalid), .host_rdata(mem_rdata),
    .rd_locked(rd_locked), .rd_start(rd_start), .rd_base(rd_base), .rd_length(rd_length), .rd_active(rd_active), .rd_done(rd_done),
    .wr_start(wr_start), .wr_base(wr_base), .wr_length(wr_length), .wr_active(wr_active), .wr_done(wr_done),
    .wr_count(wr_count),
    .rd2_start(rd2_start), .rd2_base(rd2_base), .rd2_length(rd2_length),
    .rd2_active(rd2_active), .rd2_done(rd2_done),
    .wr2_start(wr2_start), .wr2_base(wr2_base), .wr2_length(wr2_length),
    .wr2_active(wr2_active), .wr2_done(wr2_done), .wr2_count(wr2_count), .page_counts(page_counts),
    .pk_count(pk_count), .pk_end(pk_end), .pk_err(pk_err), .pk_overflow(pk_overflow), .pk_pop(pk_pop),
    .host_valid(host_valid), .host_byte(host_byte), .held_full(held_full),
    .rx_pop(rx_pop), .rx_full(rx_full), .rx_over(rx_over), .rx_hold(rx_hold));

  assign uo_out  = narrow ? {split_out, read_nibble} : read_data;
  assign uio_out = {chip_out[3], chip_out[2], chip_out[1], 4'b0, chip_out[0]};
  assign uio_oe  = {chip_oe[3],  chip_oe[2],  chip_oe[1],  4'b0, chip_oe[0]};
  wire unused = &{1'b0, host_valid, host_byte, cfg_rn};
endmodule
`default_nettype wire

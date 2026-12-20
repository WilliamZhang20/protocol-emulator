`default_nettype none
// =============================================================================
// stream_reader: reads [base, base + length) from the SRAM in order and
// offers the bytes on a valid/consume port.
//
// Credits: a read is issued only while queued bytes plus reads in flight
// fit in the FIFO, so a returning byte always has a slot (the memory has no
// response backpressure). Banks may return with different latencies, so the
// reader drains its reads in flight before it crosses into the other bank.
// start with a zero length, a region past 2048 bytes, or reads still in
// flight is refused: done and error pulse together.
// =============================================================================
module stream_reader #(
  parameter DEPTH   = 2,
  parameter PTR_W   = DEPTH > 1 ? $clog2(DEPTH) : 1,
  parameter COUNT_W = $clog2(DEPTH + 1)
) (
  input  wire               clk,
  input  wire               rst_n,
  input  wire               enable,
  input  wire               start,
  input  wire [10:0]        base,
  input  wire [10:0]        length,
  // memory side
  output wire               req,
  input  wire               ready,
  output wire [10:0]        addr,
  input  wire               rvalid,
  input  wire [7:0]         rdata,
  // stream side
  output wire               valid,
  input  wire               consume,
  output wire [7:0]         data,
  // status
  output reg                active,
  output reg                done,
  output reg                error,
  output wire [COUNT_W-1:0] queued,
  output wire [COUNT_W-1:0] outstanding
);
  reg [7:0]         fifo [0:DEPTH-1];
  reg [PTR_W-1:0]   rd, wr;
  reg [COUNT_W-1:0] count;              // bytes queued
  reg [COUNT_W-1:0] inflight;           // reads issued, not returned
  reg               inflight_bank;      // the bank they went to
  reg [10:0]        next_addr, remaining;

  wire [11:0]       end_addr = {1'b0, base} + {1'b0, length};
  wire [COUNT_W:0]  used     = {1'b0, count} + {1'b0, inflight};
  wire issue = req && ready;
  wire push  = active && rvalid;
  wire pop   = valid && consume;

  assign req         = enable && active && remaining != 0 && used < DEPTH
                       && (inflight == 0 || next_addr[10] == inflight_bank);
  assign addr        = next_addr;
  assign valid       = enable && active && count != 0;
  assign data        = fifo[rd];
  assign queued      = count;
  assign outstanding = inflight;

  localparam [31:0]      DEPTH_MINUS_ONE = DEPTH - 1;
  localparam [PTR_W-1:0] LAST = DEPTH_MINUS_ONE[PTR_W-1:0];
  function [PTR_W-1:0] advance(input [PTR_W-1:0] ptr);
    advance = ptr == LAST ? {PTR_W{1'b0}} : ptr + 1'b1;
  endfunction

  // In a two-slot ring, odd occupancy means opposite pointers.
  wire [PTR_W-1:0] tail = DEPTH == 2 ? rd ^ PTR_W'(count[0]) : wr;

  always @(posedge clk) begin
    if (!rst_n) begin
      rd <= 0; wr <= 0; count <= 0; inflight <= 0; inflight_bank <= 0;
      next_addr <= 0; remaining <= 0;
      active <= 0; done <= 0; error <= 0;
    end else if (!enable) begin
      // Reads already accepted may still return after a disarm: drop the
      // queue but keep counting them down, so no stream starts before they
      // are back.
      rd <= 0; wr <= 0; count <= 0; next_addr <= 0; remaining <= 0;
      active <= 0; done <= 0; error <= 0;
      if (rvalid && inflight != 0) inflight <= inflight - 1'b1;
    end else begin
      done <= 0;
      if (start && !active) begin
        rd <= 0; wr <= 0; count <= 0; error <= 0;
        if (inflight != 0 || length == 0 || end_addr > 2048) begin
          error <= 1;
          done  <= 1;
        end else begin
          active    <= 1;
          next_addr <= base;
          remaining <= length;
        end
      end
      if (issue) begin
        if (inflight == 0) inflight_bank <= next_addr[10];
        next_addr <= next_addr + 1'b1;
        remaining <= remaining - 1'b1;
      end
      if (push) begin
        fifo[tail] <= rdata;
        wr <= advance(wr);
      end
      if (pop) rd <= advance(rd);
      case ({push, pop})
        2'b10:   count <= count + 1'b1;
        2'b01:   count <= count - 1'b1;
        default: ;
      endcase
      if (!active && inflight != 0 && rvalid) inflight <= inflight - 1'b1;
      else case ({issue, push})
        2'b10:   inflight <= inflight + 1'b1;
        2'b01:   inflight <= inflight - 1'b1;
        default: ;
      endcase
      if (active && remaining == 0 && inflight == 0 && count == 0) begin
        active <= 0;
        done   <= 1;
      end
    end
  end

`ifdef GRID_STREAM_ASSERT
  assert property (@(posedge clk) disable iff (!rst_n || !enable) used <= DEPTH);
  assert property (@(posedge clk) disable iff (!rst_n || !enable) rvalid && active |-> inflight != 0);
  assert property (@(posedge clk) disable iff (!rst_n || !enable) req && !ready |=> req && $stable(addr));
  assert property (@(posedge clk) disable iff (!rst_n || !enable) valid && !consume |=> valid && $stable(data));
`endif
endmodule
`default_nettype wire

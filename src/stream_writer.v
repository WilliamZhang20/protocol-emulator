`default_nettype none
// =============================================================================
// stream_writer: writes the bytes offered on a valid/accept_ready port to
// [base, base + length) in the SRAM, in order.
//
// accept_ready reserves a real FIFO slot; a byte leaves the FIFO only when
// its bank accepts the write. start with a zero length or a region past
// 2048 bytes is refused: done and error pulse together.
// =============================================================================
module stream_writer #(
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
  // stream side
  input  wire               valid,
  output wire               accept_ready,
  input  wire [7:0]         data,
  // memory side
  output wire               req,
  input  wire               ready,
  output wire [10:0]        addr,
  output wire [7:0]         wdata,
  // status
  output reg                active,
  output reg                done,
  output reg                error,
  output wire [COUNT_W-1:0] queued
);
  reg [7:0]         fifo [0:DEPTH-1];
  reg [PTR_W-1:0]   rd, wr;
  reg [COUNT_W-1:0] count;
  reg [10:0]        next_addr, remaining;

  wire [11:0] end_addr = {1'b0, base} + {1'b0, length};
  wire pop  = req && ready;
  wire push = valid && accept_ready;

  assign accept_ready = enable && active && remaining != 0 && (count < DEPTH || pop);
  assign req          = enable && active && count != 0;
  assign addr         = next_addr;
  assign wdata        = fifo[rd];
  assign queued       = count;

  localparam [31:0]      DEPTH_MINUS_ONE = DEPTH - 1;
  localparam [PTR_W-1:0] LAST = DEPTH_MINUS_ONE[PTR_W-1:0];
  function [PTR_W-1:0] advance(input [PTR_W-1:0] ptr);
    advance = ptr == LAST ? {PTR_W{1'b0}} : ptr + 1'b1;
  endfunction

  // In a two-slot ring, odd occupancy means opposite pointers.
  wire [PTR_W-1:0] tail = DEPTH == 2 ? rd ^ PTR_W'(count[0]) : wr;

  always @(posedge clk) begin
    if (!rst_n || !enable) begin
      rd <= 0; wr <= 0; count <= 0; next_addr <= 0; remaining <= 0;
      active <= 0; done <= 0; error <= 0;
    end else begin
      done <= 0;
      if (start && !active) begin
        rd <= 0; wr <= 0; count <= 0; error <= 0;
        if (length == 0 || end_addr > 2048) begin
          error <= 1;
          done  <= 1;
        end else begin
          active    <= 1;
          next_addr <= base;
          remaining <= length;
        end
      end
      if (push) begin
        fifo[tail]  <= data;
        wr        <= advance(wr);
        remaining <= remaining - 1'b1;
      end
      if (pop) begin
        rd        <= advance(rd);
        next_addr <= next_addr + 1'b1;
      end
      case ({push, pop})
        2'b10:   count <= count + 1'b1;
        2'b01:   count <= count - 1'b1;
        default: ;
      endcase
      if (active && remaining == 0 && count == 0) begin
        active <= 0;
        done   <= 1;
      end
    end
  end

`ifdef GRID_STREAM_ASSERT
  assert property (@(posedge clk) disable iff (!rst_n || !enable) count <= DEPTH);
  assert property (@(posedge clk) disable iff (!rst_n || !enable) req && !ready |=> req && $stable({addr, wdata}));
`endif
endmodule
`default_nettype wire

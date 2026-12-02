`default_nettype none
// =============================================================================
// config_bank: one configuration register with two contexts. A write goes to
// the contexts selected by `write_bank` ([0] context 0, [1] context 1).
// `ctx_next` names the context active from the next cycle.
//
// The two contexts are held as `active` (the one in use, read by the cell
// straight from a register, so the context select stays off its timing
// paths) and `shadow` (the other one). A switch swaps them. `cur` records
// which context `active` holds, so writes reach the right copy. Cells that
// precompute from their configuration also get `next`, the value of the
// next cycle. (The chip uses one context: write_bank 11, ctx_next 0.)
// =============================================================================
module config_bank #(
    parameter WIDTH = 16
) (
    input  wire             clk,
    input  wire             rst_n,
    input  wire             we,
    input  wire [1:0]       write_bank,
    input  wire [WIDTH-1:0] data,
    input  wire             ctx_next,
    output wire [WIDTH-1:0] value,
    output wire [WIDTH-1:0] next
);
  reg [WIDTH-1:0] active, shadow;
  reg             cur;
  wire swap = ctx_next != cur;
  wire we_active = we && write_bank[cur];
  wire we_shadow = we && write_bank[!cur];
  wire [WIDTH-1:0] active_w = we_active ? data : active;
  wire [WIDTH-1:0] shadow_w = we_shadow ? data : shadow;
  assign next = swap ? shadow_w : active_w;

  always @(posedge clk) begin
    if (!rst_n) begin
      active <= {WIDTH{1'b0}};
      shadow <= {WIDTH{1'b0}};
      cur    <= 1'b0;
    end else begin
      // Keep the normal case local to each bank. A switch exchanges the
      // post-write values, so a write and context change on the same clock
      // still update the context selected by write_bank.
      if (swap) begin
        active <= shadow_w;
        shadow <= active_w;
      end else begin
        if (we_active)
          active <= data;
        if (we_shadow)
          shadow <= data;
      end
      cur    <= ctx_next;
    end
  end

  assign value = active;
endmodule
`default_nettype wire

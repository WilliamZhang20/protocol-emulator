`default_nettype none
// =============================================================================
// cell_config: one cell's 512 configuration bits, held inside its tile.
//
// The host writes the configuration a byte at a time through config_store,
// which stages each write and pulses `strobe` (see config_store.v). This
// cell's local byte b is vector bits [512c + 8b, +8): `sel` says the staged
// address is in this cell, `byte_` which byte. A byte's latches open while
// strobe && sel && byte_ == b, exactly as config_store did when it held them.
//
// Only the bits the cell's kind reads are stored; the rest read 0:
//   default     sink selectors [192, 228) (6 sinks x 6 bits), a logic cell
//               [192, 240) (8 sinks)
//   io          [368, 420)         timer  [368, 432)
//   crc         five sink selectors and 368 + {102, 103} (shifter link)
//   logic       [48, 192) and [312, 512) (the LUT field)
//   shifter     sinks only (its registers come over the parameter port)
// =============================================================================
module cell_config #(
  parameter KIND = 0              // 0 io, 1 timer, 2 shifter, 3 crc, 4 logic
) (
  input  wire         strobe,
  input  wire         sel,
  input  wire [5:0]   byte_,
  input  wire [7:0]   data,
  input  wire         rn,         // latch reset: store reset or clear
  output wire [511:0] cc
);
  localparam IO = 0, TIMER = 1, SHIFTER = 2, CRC = 3, LOGIC = 4;

`ifdef GRID15
  localparam CRC_SINK_BITS = 25;
`else
  localparam CRC_SINK_BITS = 30;
`endif
  function used(input integer o);
    begin
      if (o >= 192 && o < 312) used = o - 192 < (KIND == LOGIC ? 48 : KIND == CRC ? CRC_SINK_BITS : 36);
      else case (KIND)
        LOGIC:   used = (o >= 48 && o < 192) || o >= 312;
        IO:      used = o >= 368 && o < 368 + 52;
        TIMER:   used = o >= 368 && o < 368 + 64;
        CRC:     used = o == 368+102 || o == 368+103;
        default: used = 0;
      endcase
    end
  endfunction
  function byte_used(input integer b);
    integer j;
    begin
      byte_used = 0;
      for (j = 0; j < 8; j = j + 1)
        if (used(8*b + j)) byte_used = 1;
    end
  endfunction

  genvar b, j;
  generate for (b = 0; b < 64; b = b + 1) begin: byte_q
    localparam USED = byte_used(b);              // constant: evaluated at elaboration
    if (USED) begin: stored
      wire en = strobe && sel && byte_ == b;
      for (j = 0; j < 8; j = j + 1) begin: bit_
        localparam BIT = used(8*b + j);
        if (BIT) begin: latch_
          config_latch latch(.d(data[j]), .en(en), .rn(rn), .q(cc[8*b + j]));
        end else begin: zero
          assign cc[8*b + j] = 1'b0;
        end
      end
    end else begin: empty
      assign cc[8*b +: 8] = 8'd0;
    end
  end endgenerate
endmodule
`default_nettype wire

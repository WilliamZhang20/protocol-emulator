`default_nettype none
// One compiler-owned byte-stream checksum engine. Process one bit per
// clock while the serial PE exchanges the next byte. The reader supplies
// least-significant-bit-first bytes. Polynomial and residue are MSB aligned.
module temporal_fcs(
  input wire clk, enabled, rd_start, wr_start,
  input wire [71:0] cfg, input wire [3:0] control, output wire serial,
  input wire tx_valid, output wire consume, output wire [3:0] packed_width,
  input wire tx_take, tx_last, rx_take, boundary,
  input wire [7:0] tx_byte, rx_byte,
  output wire tail_valid, output wire [7:0] tail_byte,
  output wire checking, failed
);
  // Equal-run mode shares the CRC state, input byte, bit counter and
  // polynomial XOR with the other stream formats. Stop at a full output
  // byte until the serializer takes it. A partial last byte carries width.
  wire equal_run=cfg[71:64]==8'h20;
  wire direct=&cfg[71:70];
  wire append=cfg[71] && !direct, verify=cfg[70] && !direct;
  reg [31:0] state;
  reg [7:0] pending;
  reg [3:0] count;
  reg [4:0] skip;
  reg [2:0] tail;
  reg overrun;
  wire load=(append && tx_take) || (verify && rx_take);
  wire [31:0] shifted={state[30:0],1'b0};
  wire input_bit=equal_run ? pending[7] : direct ? control[3] : pending[0];
  wire [31:0] update=shifted ^ ({32{state[31]^input_bit}} & cfg[31:0]);
  assign serial=!state[31];
  reg [7:0] encoded;
  reg [3:0] filled;
  reg [2:0] streak;
  reg previous, final_input, finished;
  wire insert_bit=streak==5;
  wire trailer_phase=skip!=0;
  wire symbol=insert_bit ? !previous : trailer_phase ? state[31] : pending[7];
  wire armed=streak!=0 || !symbol;
  wire [2:0] next_run=!armed ? 0 : previous==symbol ? streak+1'b1 : 1;
  wire full=filled==8 || finished;
  assign consume=equal_run && !full && !insert_bit && count==0 && !trailer_phase && !final_input;
  assign packed_width=filled;
  assign tail_valid=equal_run ? full : append && tail!=0 && count==0;
  for (genvar i=0;i<8;i=i+1) assign tail_byte[i]=equal_run ? encoded[i] : !state[31-i];
  assign checking=verify && (count!=0 || rx_take);
  assign failed=verify && boundary && (overrun || state!=cfg[63:32]);
  // A reader may start the next descriptor while the trailer drains.
  // Equal-run mode resets on consumption of the last packed word.
  always @(posedge clk) begin
    if (!enabled || (direct && control[0]) || (append && rd_start) || (verify && (wr_start || boundary))) begin
      skip<=cfg[68:64];
      count<=0;
      tail<=0;
      filled<=0;
      streak<=0;
      previous<=1;
      final_input<=0;
      finished<=0;
      state<=equal_run ? 0 : cfg[69] ? 32'hffff0000 : 32'hffffffff;
      overrun<=0;
    end else if (equal_run) begin
      if (full) begin
        if (tx_take) begin
          filled<=0;
          finished<=0;
          if (finished) begin
            final_input<=0;
            streak<=0;
            state<=0;
          end
        end
      end else if (consume) begin
        if (tx_valid) begin
          pending<=tx_byte;
          final_input<=tx_last;
          count<=8;
        end
      end else begin
        encoded[7-filled[2:0]]<=symbol;
        filled<=filled+1'b1;
        previous<=symbol;
        streak<=next_run;
        if (insert_bit) begin
          if (final_input && !trailer_phase && count==0) finished<=1;
        end else if (trailer_phase) begin
          state<=shifted;
          skip<=skip-1'b1;
          if (skip==1 && next_run!=5) finished<=1;
        end else begin
          if (armed) state<=update;
          pending<={pending[6:0],1'b0};
          count<=count-1'b1;
          if (final_input && count==1) skip<=15;
        end
      end
    end else if (direct) begin
      if (control[1]) state<=update;
      else if (control[2]) state<=shifted;
    end else if (tail_valid && tx_take) begin
      state<={state[23:0],8'd0};
      tail<=tail-1'b1;
    end else begin
      if (count!=0) begin
        count<=count-1'b1;
        pending<={1'b0,pending[7:1]};
        state<=update;
      end
      if (load) begin
        if (append && tx_last) tail<=cfg[69] ? 2 : 4;
        if (skip!=0) skip<=skip-1'b1;
        else begin
          if (count>1) overrun<=1;
          pending<=append ? tx_byte : rx_byte;
          count<=8;
        end
      end
    end
  end
endmodule
`default_nettype wire

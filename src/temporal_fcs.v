`default_nettype none
// One compiler-owned byte-stream checksum engine. Process one bit per
// clock while the serial PE exchanges the next byte. The reader supplies
// least-significant-bit-first bytes. Polynomial and residue are MSB aligned.
module temporal_fcs(
  input wire clk, enabled, rd_start, wr_start,
  input wire [71:0] cfg, input wire [3:0] control, output wire serial,
  input wire tx_take, tx_last, rx_take, boundary,
  input wire [7:0] tx_byte, rx_byte,
  output wire tail_valid, output wire [7:0] tail_byte,
  output wire checking, failed
);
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
  wire input_bit=direct ? control[3] : pending[0];
  wire [31:0] update=shifted ^ ({32{state[31]^input_bit}} & cfg[31:0]);
  assign serial=!state[31];
  assign tail_valid=append && tail!=0 && count==0;
  for (genvar i=0;i<8;i=i+1) assign tail_byte[i]=!state[31-i];
  assign checking=verify && (count!=0 || rx_take);
  assign failed=verify && boundary && (overrun || state!=cfg[63:32]);
  always @(posedge clk) begin
    if (!enabled || (direct && control[0]) || (append && rd_start) || (verify && (wr_start || boundary))) begin
      skip<=cfg[68:64];
      count<=0;
      tail<=0;
      state<=cfg[69] ? 32'hffff0000 : 32'hffffffff;
      overrun<=0;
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

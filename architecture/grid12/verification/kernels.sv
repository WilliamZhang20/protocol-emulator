// Independent combinational contract for the generated PEak modules.
// Every input, including current line state and the full word, is free.
module temporal_contract(
  input [19:0] word, input [5:0] events,
  input [15:0] count, phase, period, input correct,
  input [2:0] ones, input line, din, tx, rx, stuffing,
  output ok
);
  wire [13:0] decoded;
  phase_control decoder(word, events, decoded);
  wire [7:0] pool = {events,2'b10};
  wire pred = pool[word[10:8]];
  wire [13:0] expected = {word[19:17],word[3:2],4'b1 << word[1:0],
                         pred ? word[7:6] : word[5:4],pred,
                         pool[word[13:11]],pool[word[16:14]]};

  wire [15:0] value;
  temporal_timer_step timer(count,phase,period,correct,value);
  wire [16:0] mid = {1'b0,phase} + {2'b0,period[15:1]};
  wire [16:0] sum = {1'b0,phase} + {1'b0,period};
  wire [16:0] raw = {1'b0,count} > mid ? sum : {1'b0,phase};
  wire [15:0] limit = raw[16] ? 16'hffff : raw == 0 ? 16'd1 : raw[15:0];

  wire [5:0] state;
  temporal_line_step encoder(ones,line,din,tx,rx,stuffing,state);
  wire skip = stuffing && ones == 6;
  wire bad = rx && skip && line == din;
  wire out_bit = rx ? din : line ^ (skip || !tx);
  wire [2:0] run_length = skip || (rx ? line != din : !tx) ? 3'd0 : ones + 3'd1;
  assign ok = decoded == expected && value == (correct ? limit : count - 16'd1)
              && state == {run_length,out_bit,bad,skip};
endmodule

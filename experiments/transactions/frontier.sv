// Byte lane with optional start, parity and end bits. External tick controls rate.
module serial_lane(input clk, run, valid, tick, input [7:0] data,
                   input strobe, rn, input [10:0] addr, input [7:0] cfg,
                   input [3:0] timer_local, output [3:0] signals, output ready);
  wire [7:0] mode;
  config_block #(.BASE(328), .MASK(8'h3f)) settings(
    .strobe(strobe), .rn(rn), .addr(addr), .data(cfg), .q(mode));
  wire enable = mode[0], prefix = mode[1], suffix = mode[2];
  wire parity = mode[3], invert = mode[4], idle = mode[5];
  reg [10:0] bits;
  reg [3:0] remaining;
  reg done;
  wire busy = remaining != 0;
  assign ready = enable && run && !busy && !done;
  assign signals = enable ? {busy, busy ? bits[0] : idle, done, done} : timer_local;
  always @(posedge clk) begin
    done <= 0;
    if (!run || !enable) remaining <= 0;
    else if (valid && ready) begin
      bits <= {idle, parity ? (^data ^ invert) : idle, data, ~idle} >> !prefix;
      remaining <= 4'd8 + {3'b0,prefix} + {3'b0,suffix} + {3'b0,parity};
    end else if (busy && tick) begin
      bits <= {idle,bits[10:1]};
      remaining <= remaining - 1'b1;
      done <= remaining == 1;
    end
  end
endmodule

// Period >= 4. Align on first high. Evaluate early, on-time and late
// transitions together one cycle after the predicted center.
module phase_vote(input clk, reset, p, input [3:0] period, input [2:0] threshold,
                  output sample);
  reg locked, prev, center, early;
  reg [3:0] left;
  reg signed [4:0] score;
  wire late = p != prev;
  wire vote = !center && (early ^ late);
  wire signed [4:0] limit = {2'b0,threshold};
  wire signed [4:0] next_score = score + (vote ? (late ? 5'sd1 : -5'sd1) : 5'sd0);
  wire advance = threshold != 0 && next_score <= -limit;
  wire delay_one = threshold != 0 && next_score >= limit;
  assign sample = locked && left == 1;
  always @(posedge clk) begin
    prev <= p;
    center <= late;
    early <= center;
    if (reset) begin
      locked <= 0;
      score <= 0;
    end else if (!locked) begin
      locked <= p;
      left <= 1;
    end else if (sample) begin
      left <= period + {3'b0,delay_one} - {3'b0,advance};
      score <= !vote || advance || delay_one || threshold == 0 ? 0 : next_score;
    end else left <= left - 1'b1;
  end
endmodule

// Record length includes the header. An accepted last byte publishes the
// verdict. 'bad' belongs to a beat and is ignored while stalled.
module record_guard #(parameter SHARED=0)(
    input clk, run, valid, ready, last, bad, input [7:0] data,
    input strobe, rn, input [10:0] addr, input [7:0] cfg,
    input [7:0] value, mask, output reject);
  wire [31:0] settings;
  config_block #(.BASE(0), .BYTES(4), .MASK(SHARED ? 32'hffff0000 : 32'hffffffff)) conf(
    .strobe(strobe), .rn(rn), .addr(addr), .data(cfg), .q(settings));
  wire [7:0] match = SHARED ? value : settings[7:0];
  wire [7:0] care = SHARED ? mask : settings[15:8];
  wire [6:0] minimum = settings[22:16], maximum = settings[30:24];
  wire check_pair = settings[23], relation = settings[31];
  reg [6:0] count;
  reg failed;
  wire mismatch = count == 0 && |((data ^ match) & care);
  wire pair_bad = count == 1 && check_pair &&
      (data[7:4] ^ data[3:0]) != {4{relation}};
  wire invalid = failed || bad || mismatch || pair_bad || count >= maximum;
  assign reject = run && valid && ready && last &&
      (invalid || count + 7'd1 < minimum || (count == 0 && check_pair));
  always @(posedge clk)
    if (!run || (valid && ready && last)) begin
      failed <= 0;
      count <= 0;
    end else if (valid && ready) begin
      failed <= invalid;
      if (!(&count)) count <= count + 1'b1;
    end
endmodule

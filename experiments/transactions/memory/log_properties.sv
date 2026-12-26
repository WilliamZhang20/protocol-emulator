// Check the integrated five-source scheduler. A continuously requesting
// source can be overtaken by at most four other grants between records.
module log_properties(input clk, run, ready, input [4:0] request,
                      input [39:0] bytes, input [4:0] eop, error);
  wire [4:0] grant;
  wire valid;
  wire [7:0] data;
  shared_rx dut(.*);
  reg past_valid=0;
  reg [7:0] expected;
  reg second;
  always @(posedge clk) begin
    past_valid <= 1;
    if (!past_valid) assume(!run);
    if (!run) second <= 0;
    else if (valid && ready) second <= !second;
    if (past_valid) begin
      assert($onehot0(grant) && !(|(grant & ~request)));
      if (!run) assert(!grant);
      if (!$past(run)) assert(!valid);
      if ($past(run && valid && !ready)) assert(valid && $stable(data));
      if (second) assert(valid && data == expected);
      if ($past(run && valid && ready && !second)) assert(valid && second);
      if (run && |request && (!valid || (second && ready))) assert(|grant);
    end
  end
  for (genvar i=0; i<5; i=i+1) begin
    reg [2:0] skips;
    wire [7:0] tag = {error[i],eop[i],2'b00,i[3:0]};
    always @(posedge clk) begin
      if (!run || !request[i] || grant[i]) skips <= 0;
      else if (|grant) skips <= skips+1'b1;
      if (past_valid) begin
        assert(skips <= 4);
        if ($past(grant[i])) assert(valid && !second && data == $past(tag));
      end
    end
  end
  always @(posedge clk)
    for (integer i=0; i<5; i=i+1)
      if (grant[i]) expected <= bytes[8*i+:8];
endmodule

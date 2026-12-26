// Unrestricted stalls, simultaneous producers, arbitrary data and stop/restart.
module memory_properties(input clk, run, ready, input [1:0] request,
                         input [15:0] bytes, input [1:0] eop, error);
  wire [1:0] pg, lg;
  wire [17:0] counts;
  wire [8:0] offset;
  wire pv, lv;
  wire [7:0] pd, ld;
  page_rx #(.N(2),.W(8)) p(.clk(clk),.run(run),.request(request),.bytes(bytes),
    .grant(pg),.counts(counts),.valid(pv),.ready(ready),.data(pd),.offset(offset));
  shared_rx #(.N(2)) l(.clk(clk),.run(run),.request(request),.bytes(bytes),
    .eop(eop),.error(error),.grant(lg),.valid(lv),.ready(ready),.data(ld));

  reg past_valid=0;
  reg [7:0] saved;
  reg second;
  always @(posedge clk) begin
    past_valid <= 1;
    if (!past_valid) assume(!run);
    if (!run) second <= 0;
    else if (lv && ready) second <= !second;
    if (|lg) saved <= lg[0] ? bytes[7:0] : bytes[15:8];
    if (past_valid) begin
      assert((pg & ~request)==0 && pg!=3);
      assert((lg & ~request)==0 && lg!=3);
      if (!run) assert(pg==0 && lg==0);
      if (!$past(run)) assert(!pv && !lv && counts==0);
      if ($past(run && pv && !ready))
        assert(pv && $stable({offset,pd}));
      if ($past(run && lv && !ready))
        assert(lv && $stable(ld));
      if (second) assert(lv && ld==saved);
      if ($past(run && lv && ready && !second)) assert(lv && second);
      if (pv) assert(offset[7:0] == (offset[8] ? counts[16:9] : counts[7:0]));
    end
  end
  for (genvar i=0; i<2; i=i+1) begin
    wire [8:0] used = counts[9*i+:9];
    wire commit = pv && ready && offset[8]==i;
    wire [7:0] tag = {error[i],eop[i],2'b00,i[3:0]};
    always @(posedge clk) if (past_valid) begin
      assert(used<=256);
      if (used==256) assert(!pg[i] && !commit);
      if ($past(run)) begin
        assert(used==$past(used)+$past(commit));
        if ($past(pg[i])) assert(pv && offset[8]==i && pd==$past(bytes[8*i+:8]));
        if ($past(lg[i])) assert(lv && !second && ld==$past(tag));
      end
    end
  end
endmodule

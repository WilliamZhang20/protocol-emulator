// RTL mesh simulation. Drive both CRCs through actual configurable row events.
module dual_crc_tb;
  localparam W = `AUX_WIDTH;
  reg clk=0, rst_n=0, run=0, strobe=0, we=0;
  reg [3:0] events=0;
  reg [10:0] addr=0;
  reg [7:0] data=0;
  reg [2:0] pa=0;
  reg [15:0] pd=0;
  wire ready;
  mesh dut(.clk(clk),.rst_n(rst_n),.run_req(run),.ready(ready),
    .host_ev(events),.cfg_strobe(strobe),.cfg_addr(addr),.cfg_data(data),
    .cfg_rn(rst_n),.cfg_top(528'b0),.param_we(we),.param_cell(4'd15),
    .param_addr(pa),.param_data(pd),.pins(8'b0),.seen_clear(1'b0),
    .rd_data(16'b0),.rd_valid(1'b0),.wr_ready(1'b0),.rd2_data(9'b0),
    .rd2_valid(1'b0),.wr2_ready(1'b0),.rx_pop(15'b0));
  task tick; begin #2 clk=1; #2 clk=0; #1; end endtask
  task bytes(input integer base, input integer n, input [127:0] value);
    integer j;
    for(j=0;j<n;j=j+1) begin
      addr=base+j; data=value[j*8+:8]; #1 strobe=1; #1 strobe=0; #1;
    end
  endtask
  task param_write(input integer a,input [15:0] v);
    begin we=1;pa=a;pd=v;tick();we=0;end
  endtask
  integer i;
  reg [31:0] a;
  reg expected_match;
  reg [W-1:0] b, poly;
  reg [3:0] prev;
  initial begin
    tick(); rst_n=1; repeat(9) tick();
    if (!ready) $fatal(1,"load");
    bytes(996,5,{10'd27,10'd26,10'd25,10'd24});
    bytes(200,4,{5'd0,5'd21,5'd0,5'd20,5'd0});
    bytes(260,3,{5'd22,5'd21,5'd20,5'd23});
    bytes(256,1,8'h39); // east tracks carry match, raw, serial
    param_write(0,16'h1db7); param_write(1,16'h04c1); param_write(6,16'h005f);
    for (i=0;i<3;i=i+1) begin
      run=0; events=0;
      poly=i==0 ? (5'h05 << (W-5)) : i==1 ? (16'h8005 << (W-16)) : W==32 ? 32'h04c11db7 : 32'h1021;
      b=i==0 ? (5'h1f << (W-5)) : {W{1'b1}};
      bytes(264,W/8,poly); bytes(264+W/8,W/8,b);
      tick(); tick(); run=1; a=0; prev=0;
      repeat(512) begin
        events=4'($random);
        if(i==2) begin
          events[3]=0;
          events[0]=1;
        end
        expected_match=(b==0);
        if(prev[0]) a=(a<<1)^({32{a[31]^prev[1]}} & 32'h04c11db7);
        if(prev[3]) b=i==0 ? (5'h1f << (W-5)) : {W{1'b1}};
        else if(prev[0]) b=(b<<1)^({W{b[W-1]^prev[2]}} & poly);
        else if(prev[1]) b=b<<1;
        tick();
        if (dut.shared_crc.value !== a || dut.aux_crc.state !== b)
          $fatal(1,"state A %h/%h B %h/%h",dut.shared_crc.value,a,dut.aux_crc.state,b);
        if (dut.incoming[10][2:0] !== dut.aux_outputs || dut.incoming[10][2:0] !== {~b[W-1],b[W-1],expected_match})
          $fatal(1,"injection");
        prev=events;
      end
    end
    $display("PASS dual CRC width %0d",W); $finish;
  end
endmodule

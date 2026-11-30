`default_nettype none
module grid_stream_link #(parameter WIDTH=20)(input wire [WIDTH-1:0] in,output wire [WIDTH-1:0] out);
  assign out=in;
endmodule
// NC clients (client 0 the host, then the stream readers and writers),
// round-robin per single-port bank: a waiting client is denied at most NC-1
// grants (arbiter_bound_tb). The host bank is configured while disarmed.
// Stream requests select a bank from their current address, allowing an
// ordered stream to cross banks. Read returns are tagged by grant and have
// no response backpressure; the reader drains outstanding reads before
// crossing to preserve ordering.
module grid_stream_bank #(parameter USE_MACRO=0, NC=3)(
  input wire clk,rst_n,enable,input wire [NC-1:0] req,we,
  input wire [10*NC-1:0] addr,input wire [8*NC-1:0] wdata,
  output reg [NC-1:0] ready,output reg [NC-1:0] rvalid,output wire [7:0] rdata);
  reg [2:0] next_priority;reg [2:0] choice;reg found;
  integer k;integer candidate;
  always @* begin
    ready=0;choice=0;found=0;
    for(k=0;k<NC;k=k+1) begin
      candidate={29'b0,next_priority}+k;
      if(candidate>=NC) candidate=candidate-NC;
      if(!found && req[candidate] && enable && rst_n) begin
        ready[candidate]=1;choice=candidate[2:0];found=1;
      end
    end
  end
  // The granted client's address and data (ready is one-hot): an AND-OR
  // over constant slices.
  reg [9:0] selected_addr;reg [7:0] selected_data;integer j;
  always @* begin
    selected_addr=0;selected_data=0;
    for(j=0;j<NC;j=j+1) if(ready[j]) begin
      selected_addr=selected_addr|addr[10*j+:10];selected_data=selected_data|wdata[8*j+:8];
    end
  end
  wire selected_we=|(ready & we);
  // With the macro, its pins are registered (program_memory PIN_REG): read
  // data returns one clock later, and rvalid with it.
  experiment_memory_bank #(.USE_MACRO(USE_MACRO),.PIN_REG(USE_MACRO)) bank(clk,|ready,selected_we,selected_addr,selected_data,rdata);
  reg [NC-1:0] issued;
  always @(posedge clk) begin
    if(!rst_n) begin next_priority<=0;rvalid<=0;issued<=0;end
    else begin
      issued<=ready & ~we;
      rvalid<=USE_MACRO!=0 ? issued : ready & ~we;
      if(|ready) next_priority<=choice==NC-1 ? 3'd0 : choice+3'd1;
    end
  end
endmodule

// Two banks. Client 0 is the host (its bank: routes[0], written while
// disarmed); clients 1..NC-1 are streams, each on the bank its address bit
// 10 selects (stream_banks[i-1]). Each client's read data comes from the
// bank that answered it.
module grid_stream_memory #(parameter USE_MACRO=0, NC=3)(
  input wire clk,rst_n,enable,cfg_we,input wire [2:0] cfg_routes,input wire [NC-2:0] stream_banks,
  input wire [NC-1:0] req,we,input wire [10*NC-1:0] addr,input wire [8*NC-1:0] wdata,
  output wire [NC-1:0] ready,rvalid,output wire [8*NC-1:0] rdata);
  reg [2:0] routes;
  wire [NC-1:0] on1={stream_banks,routes[0]};
  wire [NC-1:0] ready0,ready1,valid0,valid1;
  wire [7:0] data0,data1;
  grid_stream_bank #(.USE_MACRO(USE_MACRO),.NC(NC)) row2_col0(clk,rst_n,enable,req & ~on1,we,addr,wdata,ready0,valid0,data0);
  grid_stream_bank #(.USE_MACRO(USE_MACRO),.NC(NC)) row2_col2(clk,rst_n,enable,req & on1,we,addr,wdata,ready1,valid1,data1);
  assign ready=ready0|ready1;
  assign rvalid=valid0|valid1;
  genvar i;
  generate for(i=0;i<NC;i=i+1) begin: rd
    assign rdata[8*i+:8]=valid1[i] ? data1 : data0;
  end endgenerate
  always @(posedge clk) begin
    if(!rst_n) routes<=0;
    else if(!enable && cfg_we) routes<=cfg_routes;
  end
endmodule
`default_nettype wire

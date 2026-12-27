// Area probe. Each target exposes the same 512 parallel configuration bits.
// Serial gets an ideal shift clock, excluding its clock gate and deserializer.
module serial_bank(input wire shift_clk, serial_in, output reg [511:0] q);
  wire [511:0] shifted;
  for (genvar i=0;i<64;i=i+1) begin: stage
    wire previous;
    if (i==0) assign previous=serial_in;
    else assign previous=q[8*i-1];
    config_shift shift(q[8*i+:8],previous,shifted[8*i+:8]);
  end
  always @(posedge shift_clk) q<=shifted;
endmodule

module token_bank(input wire clk, clear, advance, strobe, input wire [7:0] data,
                  output wire [511:0] q);
  reg [63:0] active;
  wire [63:0] following;
  config_byte_token shift(active,clear,advance,following);
  always @(posedge clk) active<=following;
  for (genvar i=0;i<64;i=i+1) begin: stage
    config_block byte_store(strobe && active[i],11'd0,data,1'b1,q[8*i+:8]);
  end
endmodule

module indexed_bank(input wire strobe, input wire [7:0] data,
                    input wire [5:0] index, output wire [511:0] q);
  config_block #(.BYTES(64)) store(strobe,{5'd0,index},data,1'b1,q);
endmodule

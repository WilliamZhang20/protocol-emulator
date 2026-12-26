// Combinational proof, independent of the 1,354-image census. Include
// high and low constants and every selector address, even unused codes.
module proof(input wire [59:0] sources, input wire [71:0] cfg,
             input wire [5:0] used, input wire [5:0] address);
  wire [63:0] pool = {2'b00,sources,2'b10};
  wire [11:0] paired, shared;
  wire [7:0] reference;
  wire [2:0] flat;
  pad_pick #(.LOW(2)) a(pool,address,flat[0]);
  pad_pick #(.LOW(3)) b(pool,address,flat[1]);
  pad_pick #(.LOW(4)) c(pool,address,flat[2]);
  always @* assert(flat == {3{pool[address]}});
  pad_pairs d(pool,cfg,used,paired);
  pad_pool e(pool,cfg,shared);
  assign reference[1:0] = 2'b10;
  for (genvar i=0;i<6;i=i+1) begin: emit
    localparam J = i==0 ? 1 : i==1 ? 0 : i==2 ? 5 : i==5 ? 2 : i==3 ? 4 : 3;
    wire [5:0] value = cfg[12*i+:6];
    wire [5:0] oe = cfg[12*i+6+:6];
    wire [5:0] other = cfg[12*J+6+:6];
    wire conflict = used[J] && oe>1 && other>1 && other!=oe;
    assign reference[i+2] = pool[value];
    always @* begin
      assert(paired[2*i] == pool[value]);
      if (used[i]) assert(paired[2*i+1] == (!conflict && pool[oe]));
      assert(shared[2*i] == reference[oe[2:0]]);
      assert(shared[2*i+1] == reference[oe[5:3]]);
    end
  end
endmodule

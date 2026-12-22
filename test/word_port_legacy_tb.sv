// RTL-only test of the original 6-bit gate, compatibility aliases and flags.
// Force only the fabric source list and run enable. Drive all 64 selectors
// over the same byte bus as the host.
module check;
  reg clk=0,strobe=0,rn=0,clear=0,avail=0;
  reg [10:0] addr;
  reg [7:0] data;
  reg [59:0] sources;
  reg [1:0] crc, status;
  mesh m(.clk(clk),.rd_valid(avail),.seen_clear(clear),.cfg_strobe(strobe),.cfg_addr(addr),.cfg_data(data),.cfg_rn(rn));
  assign m.crc_result=crc;
  assign m.tap_match=status[0];
  assign m.tap_mismatch=status[1];
  task write(input [10:0] a,input [7:0] d);
    begin addr=a;data=d; #1 strobe=1; #1 strobe=0; #1;end
  endtask
  integer i,j;
  reg [63:0] values;
  reg [3:0] expected;
  initial begin
    force m.run=1;
    force m.word_source=sources;
    #1 rn=1;
    for(i=0;i<64;i=i+1) begin
      write(411,i<<6); write(412,i>>2); write(443,(i&1)<<2);
      clear=1; #1 clk=1; #1 clk=0; clear=0;
      expected=0;
      if(m.seen[27:24]!==0) $fatal;
      for(j=0;j<32;j=j+1) begin
        {status,avail,crc}=j;
        sources={$random,$random};
        values={2'b00,sources,2'b10};
        #1;
        if(m.gate_open!==values[i]) $fatal(1,"gate %d",i);
        if(m.local_out[6]!=={status,i[0]?crc[1]:avail,crc[0]}) $fatal;
        expected=expected|m.local_out[6];
        clk=1; #1 clk=0;
        if(m.seen[27:24]!==expected) $fatal;
      end
    end
    $display("legacy selector and sticky checks passed");
  end
endmodule

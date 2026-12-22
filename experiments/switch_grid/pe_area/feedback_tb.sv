// Exercise the generated candidate via its parameter port and five tile inputs.
module feedback_tb;
  reg clk=0, rst_n=0, enable=0, we=0;
  reg [2:0] addr;
  reg [15:0] data;
  reg [63:0] lines=0;
  wire [31:0] value;
  wire out, tail, ok;
  crc_pe dut(.clk(clk),.rst_n(rst_n),.enable(enable),.cfg_we(we),
      .cfg_addr(addr),.cfg_data(data),.lines(lines),.link_absorb(2'b0),
      .link_bit(2'b0),.link_emit(2'b0),.value(value),.out(out),.tail_out(tail),.ok(ok));
  task tick;
    begin #1 clk=1; #1 clk=0; #1; end
  endtask
  task write(input [2:0] a, input [15:0] v);
    begin we=1; addr=a; data=v; tick; we=0; end
  endtask
  integer width, i, hits=0;
  reg [31:0] state, mask, pattern, next_state;
  reg match;
  reg [127:0] visited;
  initial begin
    tick; rst_n=1;
    write(0,1); write(1,0);
    write(4,2 | (1<<6)); // absorb line 2, data line 33
    write(5,3 | (1<<6)); // emit line 3, init line 1
    for (width=1; width<=32; width=width+1) begin
      enable=0;
      mask=32'hffffffff>>(32-width);
      pattern=32'ha53caf53 & mask;
      write(2,pattern[15:0]); write(3,pattern[31:16]);
      write(6,16'h0800 | (width-1));
      tick; enable=1; state=0;
      for (i=0; i<256; i=i+1) begin
        lines=0;
        lines[1]=i==130;
        lines[2]=i<96 || i%5!=0;
        lines[3]=i>=96 && i%3==0;
        lines[33]=i<width ? pattern[width-1-i] : $random;
        match=state==pattern;
        next_state=state;
        if (lines[1]) next_state=0;
        else if (lines[2] || lines[3])
          next_state=((state<<1) | (lines[2] && lines[33])) & mask;
        tick;
        if (value!==next_state || ok!==match || out!==~next_state[width-1] || tail!==out)
          $fatal(1,"width=%0d cycle=%0d",width,i);
        if (i==width && ok) hits=hits+1;
        state=next_state;
      end
    end
    if (hits!=32) $fatal;
    $display("All 32 pattern widths passed, 8192 capture/emit/hold cycles");
    // Reconfigure the same register as a free-running 7-bit sequence.
    enable=0; lines=0;
    write(0,9); write(6,16'h0026); tick;
    enable=1; lines[2]=1; visited=0;
    for (i=0; i<127; i=i+1) begin
      if (value==0 || value>127 || visited[value]) $fatal;
      visited[value]=1;
      tick;
    end
    if (value!==127 || !(&visited[127:1])) $fatal;
    $display("All 127 nonzero sequence states visited before repetition");
  end
endmodule

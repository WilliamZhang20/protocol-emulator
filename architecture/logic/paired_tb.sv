// Independent transition model for the dual-CRC logic tile.
module test;
  reg clk=0, rst_n=0, run=0, hw=0;
  reg [343:0] cfg;
  reg [7:0] in;
  reg [3:0] hdata, hmask;
  wire [3:0] loc;
  logic_pe #(.PAIRED_LUTS(1)) dut(.*);
  reg [7:0] q=0, d, result;
  reg [3:0] h=0, expected;
  reg [19:0] pool;
  reg [29:0] f;
  reg [7:0] enables;
  reg [3:0] addr;
  integer i, k;
  function automatic bit pick(input integer lane, input integer source);
    if (source < 6) pick = in[(source+lane)%6];
    else if (source >= 14 && source < 18) pick = h[(source-14+lane)%4];
    else pick = pool[source];
  endfunction
  reg [3:0] a,b;
  reg [7:0] c,e;
  initial begin
    for(i=0;i<4096;i=i+1) begin
      cfg = {$urandom,$urandom,$urandom,$urandom,$urandom,$urandom,
             $urandom,$urandom,$urandom,$urandom,$urandom};
      {hw,hmask,hdata,in}=$urandom;
      rst_n=i%113!=0;
      run=i%19!=0;
      enables={1'b0,in[5:0],1'b1};
      if(cfg[248]) enables[6:5]=in[7:6];
      pool={in[7:6],h,q,in[5:0]};
      for(k=7;k>=0;k=k-1) begin
        f=cfg[30*k+:30];
        a={in[6],pick(k,17),q[4],pick(k,1)};
        b={q[5],q[3],pick(k,4),pick(k,2)};
        c={pick(k,14),q[7],q[5],q[2],q[1],q[0],pick(k,5),pick(k,3)};
        e={in[7],pick(k,16),pick(k,15),pick(k,14),q[6],q[4],q[1],pick(k,0)};
        addr={e[f[25:23]],c[f[22:20]],b[f[19:18]],a[f[17:16]]};
        result[k]=f[addr];
        d[k]=result[k];
        if(cfg[343] && q[4] && (k==4 || k==5)) d[k]=result[k+2];
        if(cfg[343] && k<4) d[k]=rst_n && d[k];
        else if(!rst_n || !run) d[k]=f[29];
        else if(!enables[f[28:26]]) d[k]=q[k];
      end
      #2; clk=1; #2; clk=0;
      q=d;
      if(!rst_n || !run) h=0;
      else if(hw) h=(h&~hmask)|(hdata&hmask);
      for(k=0;k<4;k=k+1) expected[k]=cfg[240+k]?q[k+4]:cfg[244+k]?q[(k+1)%4]:q[k];
      if(dut.q!==q || dut.h!==h || loc!==expected) $fatal(1,"cycle %d",i);
    end
    $display("PASS 4096 randomized logic PE cycles");
  end
endmodule

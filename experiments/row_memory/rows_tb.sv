`timescale 1ns/1ps
module rows_tb #(parameter DUAL=1);
  bit clk, rst_n, host_req, host_we, chain_read, chain_write;
  bit [1:0] chains, host_en, array_en, period_minus_one;
  bit [10:0] host_addr;
  bit [7:0] host_wdata;
  wire host_ready, host_rvalid;
  wire [7:0] host_rdata;
  bit [5:0] start;
  bit [59:0] base;
  bit [65:0] length;
  bit [23:0] site;
  bit [11:0] slot, rx_valid, tx_ready;
  bit [95:0] rx_data;
  wire [11:0] rx_ready, tx_valid, tx_last;
  wire [95:0] tx_data;
  wire [5:0] busy, done, last;
  bit [1:0] crc_clear;
  bit [3:0] crc_route;
  bit [63:0] crc_poly, crc_seed;
  wire [89:0] crc_state;
  rows #(.W(2),.DUAL(DUAL),.PREFETCH(1),.CRC(2)) dut(.*);
  always #5 clk=~clk;
  integer addr[0:11], remain[0:11], pending[0:11], sent[0:11];
  integer fd, cases, n, i, p, t, a, j;
  reg [5:0] launched, expected, completed;
  reg [11:0] held;
  reg [95:0] previous;
  reg [11:0] prior_last;
  reg [7:0] reference[0:2047];
  string path;
  function automatic [7:0] pattern(input integer id, offset);
    pattern=8'(id*19+offset*37+(offset>>8));
  endfunction
  function automatic [31:0] checksum(input [7:0] data, input [31:0] poly);
    checksum='1;
    for (integer k=0;k<8;k=k+1)
      checksum=(checksum<<1) ^ ((checksum[31]^data[k]) ? poly : 0);
  endfunction
  task automatic step;
    begin @(posedge clk); @(negedge clk); end
  endtask
  initial begin
    if (!$value$plusargs("vectors=%s",path)) $fatal;
    fd=$fopen(path,"r");
    if (fd==0) $fatal;
    step(); rst_n=1; host_en=3;
    // Independent ownership masks. Reject a host access to an array bank.
    host_en=1; host_req=1; host_addr=1024; #1;
    if(host_ready) $fatal;
    step(); host_en=3; host_we=1;
    for (a=0;a<2048;a=a+1) begin
      host_addr=a[10:0]; host_wdata=pattern(17,a);
      reference[a]=host_wdata;
      step();
    end
    host_req=0; host_we=0;
    // Use different polynomials and different rows simultaneously. Each
    // transfer uses the initial SRAM contents so later vectors stay independent.
    crc_poly={32'h80050000,32'h04c11db7}; crc_seed='1;
    array_en=3; tx_ready='1;
    for (i=0;i<3;i=i+1) begin
      crc_clear=3; step(); crc_clear=0;
      crc_route={2{2'(i+1)}};
      length=0; site=0; start=0;
      for (j=0;j<2;j=j+1) begin
        length[11*(3*j+i)+:11]=1;
        site[4*(3*j+i)+:4]=4'(4*j);
        start[3*j+i]=1;
        rx_data[32*j+:8]=reference[1024*j];
        rx_valid[4*j]=i!=0;
      end
      step(); start=0;
      repeat (20) step();
      for (j=0;j<2;j=j+1)
        if (crc_state[45*j+:45] !== {13'b0,checksum(reference[1024*j],crc_poly[32*j+:32])})
          $fatal(1,"edge CRC bank %d descriptor %d",j,i);
    end
    crc_route=0; rx_valid=0; tx_ready=0;
    while (!$feof(fd)) begin
      n=$fscanf(fd,"%h %h %h %h %h %h %h\n",period_minus_one,chains,
                launched,base,length,site,slot);
      if (n!=7) $fatal(1,"invalid vector");
      {chain_write,chain_read}=chains;
      cases=cases+1;
      expected=0; completed=0; held=0;
      for (p=0;p<12;p=p+1) begin
        remain[p]=0; pending[p]=0; sent[p]=0;
      end
      for (i=0;i<6;i=i+1) if (length[11*i+:11]!=0) begin
        expected[i]=1;
        p=int'(site[4*i+:4]);
        if (i%3==0) begin
          if (remain[p]==0) addr[p]=1024*(i/3)+int'(base[10*i+:10]);
          remain[p]=remain[p]+int'(length[11*i+:11]);
        end else begin
          pending[p]=pending[p]+int'(length[11*i+:11]);
        end
      end
      // Exercise both ping-pong orientations on single-bank transfers.
      array_en={|expected[5:3],|expected[2:0]};
      host_en=array_en==3 ? 3 : ~array_en;
      host_addr=host_en[0] ? 0 : 1024;
      start=launched; step(); start=0;
      t=0;
      while (completed!=expected || |tx_valid) begin
        if (t>20000) $fatal(1,"hang %d",cases);
        // Continuous hostile read traffic alternates banks after each grant.
        host_req=1;
        for(p=0;p<12;p=p+1) begin
          rx_valid[p]=pending[p]>0;
          rx_data[8*p+:8]=pattern(p,sent[p]);
          tx_ready[p]=((t+p)%11)>=5;
        end
        #1;
        if (|(completed & done)) $fatal(1,"duplicate completion");
        completed=completed | done;
        for(p=0;p<12;p=p+1) begin
          if(held[p] && (!tx_valid[p] || tx_data[8*p+:8]!==previous[8*p+:8] ||
                          tx_last[p]!==prior_last[p])) $fatal(1,"unstable");
          if(tx_valid[p] && tx_ready[p]) begin
            if(remain[p]<=0 || tx_last[p] !== (remain[p]==1) ||
               tx_data[8*p+:8]!==reference[addr[p]]) $fatal(1,"read %d %d %d",cases,p,t);
            addr[p]=addr[p]+1; remain[p]=remain[p]-1;
          end
          if(rx_ready[p] && rx_valid[p]) begin
            sent[p]=sent[p]+1; pending[p]=pending[p]-1;
          end
        end
        held=tx_valid & ~tx_ready; previous=tx_data; prior_last=tx_last;
        if(host_ready && host_en==3) begin step(); host_addr=host_addr^1024; end
        else step();
        t=t+1;
      end
      rx_valid=0; host_req=0; step(); step();
      array_en=0; host_en=3;
      for(p=0;p<12;p=p+1)
        if(remain[p]!=0 || pending[p]!=0) $fatal(1,"short transfer");
      for(i=0;i<6;i=i+1) if(i%3!=0 && expected[i]) begin
        p=int'(site[4*i+:4]);
        for(j=0;j<length[11*i+:11];j=j+1) begin
          a=1024*(i/3)+int'(base[10*i+:10])+j;
          reference[a]=pattern(p,j+((i==5 && chain_write) ? int'(length[22+:11]) : 0));
          host_addr=a[10:0]; host_req=1; step(); host_req=0; step();
          if(!host_rvalid || host_rdata!==reference[a]) $fatal(1,"write %d %d",cases,a);
        end
      end
    end
    if(cases==0) $fatal;
    $display("PASS dual=%d cases=%d",DUAL,cases);
    $finish;
  end
endmodule

module guard_tb;
  reg clk=0, run=0, valid=1, ready=1, last=0, bad=0, strobe=0, rn=0;
  reg [10:0] addr;
  reg [7:0] data=0, cfg, value, mask;
  wire private_bad, shared_bad;
  record_guard a(.reject(private_bad), .*);
  record_guard #(.SHARED(1)) b(.reject(shared_bad), .*);
  integer checks=0;
  task cycle;
    #1; clk=1; #1; clk=0;
  endtask
  task profile(input [31:0] settings);
    run=0; cycle(); rn=1;
    {mask,value}=settings[15:0];
    for (integer i=0; i<4; i++) begin
      addr=i; cfg=settings[8*i+:8]; #1; strobe=1; #1; strobe=0; #1;
    end
    run=1;
  endtask
  task beat(input [7:0] byte_in, input stop, fault, expected);
    data=byte_in; last=stop; bad=fault; #1;
    if ({private_bad,shared_bad} !== {2{expected}})
      $fatal(1,"check %d data %h",checks,data);
    checks=checks+1;
    cycle();
  endtask
  initial begin
    profile(32'h8c84ff80); // sync, complement pair, 4..12 bytes
    for (integer pid=0; pid<256; pid++) begin
      beat('h80,0,0,0); beat(pid,0,0,0); beat(0,0,0,0);
      beat(0,1,0,(pid[7:4]^pid[3:0])!=15);
    end
    profile(32'h0302f0a0); // masked prefix, 2..3 bytes
    for (integer h=0; h<256; h++)
      for (integer n=1; n<=4; n++) begin
        ready=0; beat(0,1,1,0); ready=1;
        for (integer i=0; i<n; i++)
          beat(i ? 0 : h,i==n-1,0,i==n-1 && (h[7:4]!=10 || n<2 || n>3));
      end
    profile(32'h02820000); // second byte repeats nibble
    beat(1,0,0,0); beat('h55,1,0,0);
    beat(1,0,0,0); beat('h56,1,0,1);
    profile(32'h7f010000); // length only
    beat(0,0,1,0); beat(0,1,0,1);
    repeat (130) beat(0,0,0,0);
    beat(0,1,0,1); beat(0,1,0,0);
    $display("%d checks passed", checks);
  end
endmodule

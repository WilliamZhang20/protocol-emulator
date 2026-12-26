module link_tb;
    reg clk=0, reset=1, start=0, active=0, p=0, n=0;
    reg valid=0, finish=0, partial=0, decode_err=0;
    reg [7:0] data=0;
    wire bad, reject, data_ok;
    line_fault lf(.*);
    packet_guard guard(.fault(decode_err || bad), .*);
    reg arm=0, sent=0, ack=0, expired=0;
    wire restart, held, commit, busy, req, available, error;
    reg ready=1, rvalid=0, consume=0;
    wire [10:0] addr;
    wire [7:0] out;
    reg [7:0] rdata;
    reg [10:0] length;
    rewind controller(.idle(!busy), .*);
    stream_reader reader(.clk(clk), .rst_n(!reset), .enable(1'b1),
        .start(arm || restart), .base(11'd32), .length(length),
        .req(req), .ready(ready), .addr(addr), .rvalid(rvalid), .rdata(rdata),
        .valid(available), .consume(consume), .data(out), .active(busy), .error(error));
    always @(posedge clk) begin
        rvalid <= ready && req;
        rdata <= addr[7:0] ^ 8'hac;
    end
    task tick;
        begin #1; clk=1; #1; clk=0; #1; end
    endtask
    wire recognized, timeout_pulse;
    ack_window timer(.ack(recognized), .expired(timeout_pulse), .*);
    integer i, j, k, pass, wait_cycles, worst=0;
    initial begin
        tick; reset=0;
        for (i=0; i<256; i=i+1) begin
            start=1; tick; start=0;
            valid=1; data=8'h80; tick; data=i; tick; valid=0;
            finish=1; tick; finish=0;
            if (data_ok !== (i==195 || i==75)) $fatal(1,"PID %d",i);
        end
        for (i=0; i<5; i=i+1) begin
            active=1; start=1; tick; start=0;
            valid=1; data=i==0 ? 8'h81 : 8'h80; tick;
            data=8'hc3; tick; valid=0;
            decode_err=i==1; p=i==2; n=p; tick;
            decode_err=0; p=0; n=0; tick;
            if (bad !== (i==2)) $fatal(1,"line fault");
            partial=i==3; finish=1; tick; finish=0; partial=0;
            if (data_ok !== (i==4)) $fatal(1,"guard %d",i);
        end
        for (i=0; i<4; i=i+1) begin
            sent=1; tick; sent=0; start=1; tick; start=0;
            valid=1; data=8'h80; tick;
            data=i==1 ? 8'h5a : 8'hd2; tick;
            if (i==2) tick;
            valid=0; finish=1; partial=i==3; #1;
            if (recognized !== (i==0)) $fatal(1,"ACK check");
            if (timeout_pulse !== (i!=0)) $fatal(1,"close ACK window");
            tick; finish=0; partial=0;
        end
        sent=1; tick; sent=0;
        repeat (1055) tick;
        if (!timeout_pulse) $fatal(1,"deadline");
        tick;
        if (timeout_pulse) $fatal(1,"timeout width");
        for (length=2; length<=10; length=length+1)
          for (k=0; k<=4; k=k+1) begin
            arm=1; tick; arm=0;
            for (pass=0; pass<3; pass=pass+1) begin
                wait_cycles=0;
                for (j=0; j<length; j=j+1) begin
                    ready=0; repeat(k) tick; ready=1;
                    while (!available) begin
                        tick; wait_cycles=wait_cycles+1;
                        if (wait_cycles>100) $fatal(1,"timeout");
                    end
                    if (j==0 && pass>0 && wait_cycles+k>worst) worst=wait_cycles+k;
                    if (out !== ((32+j)^172) || !held || error) $fatal(1,"reader");
                    consume=1; tick; consume=0;
                end
                sent=1; tick; sent=0;
                expired=1; ack=pass==2; #1;
                if (commit !== ack) $fatal(1,"commit");
                tick; expired=0; ack=0;
                if (restart !== (pass!=2)) $fatal(1,"restart");
                tick;
            end
            if (held || busy || error) $fatal(1,"release");
          end
        $display("PASS 256 PIDs, 5 fault/control cases, 45 SRAM transactions x 3 sends; max refill %0d clocks after restart",worst);
        $finish;
    end
endmodule

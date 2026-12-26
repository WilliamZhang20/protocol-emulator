module phase_tb;
    reg clk=0, reset=1, p=0;
    wire fixed, tracking;
    reg delayed, centered;
    wire filtered;
    phase_probe #(.TRACK(2)) c(.sample(filtered), .*);
    phase_probe #(.TRACK(0)) a(.sample(fixed), .*);
    phase_probe #(.TRACK(1)) b(.sample(tracking), .*);
    integer ch;
    initial begin
        while (!$feof('h80000000)) begin
            ch = $fgetc('h80000000);
            if (ch >= 0) begin
                reset = ch == 10;
                p = ch == 49;
                #1;
                if (reset) $write("\n");
                else begin
                    if (delayed) $write("%s", p ? "A" : "a");
                    if (centered) $write("%s", p ? "C" : "c");
                    if (tracking) $write("%s", p ? "B" : "b");
                end
                delayed = fixed;
                centered = filtered;
                clk=1; #1; clk=0; #1;
            end
        end
    end
endmodule

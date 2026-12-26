// Sweep an edge every ten bit periods. Count samples by actual sender bit,
// so a skipped pulse cannot masquerade as a small modulo phase error.
module phase;
    reg clk = 0, rst_n, arm, start, aux;
    reg [15:0] mode;
    wire tick;
    timer_pe #(.LIVE(0), .RESYNC(2)) dut(
        .clk(clk), .rst_n(rst_n), .arm(arm), .cfg_we(!arm),
        .cfg_first(16'd32), .cfg_period(16'd64), .phase(16'd32), .mode(mode),
        .live_we(1'b0), .live_first(16'd0), .live_period(16'd0),
        .start(start), .stop(1'b0), .aux(aux), .tick(tick)
    );
    task step;
        begin #1 clk = 1; #1 clk = 0; end
    endtask

    integer period, jump, jitter, bit_index, cycle, samples, errors, worst, delta;
    initial begin
        for (period = 62; period <= 66; period = period + 1)
        for (jump = -1; jump <= 16; jump = jump + 1)
        if (jump <= 0 || jump == 4 || jump == 16)
        for (jitter = 0; jitter <= 2; jitter = jitter + 2) begin
            rst_n = 0; arm = 0; start = 0; aux = 0;
            mode = jump < 0 ? 0 : (jump << 8) | 3;
            step;
            rst_n = 1; step;
            arm = 1; start = 1; step;
            start = 0; errors = 0; worst = 0;
            for (bit_index = 0; bit_index < 120; bit_index = bit_index + 1) begin
                samples = 0;
                for (cycle = 1; cycle <= period; cycle = cycle + 1) begin
                    // Alternately early and late observed sync pulses.
                    aux = ((bit_index + 1) % 20 == 10 && cycle == period - jitter)
                       || ((bit_index + 1) % 20 == 0 && cycle == period && jitter == 0)
                       || (bit_index > 0 && bit_index % 20 == 0 && cycle == jitter);
                    if (jump < 0) aux = 0;
                    step;
                    if (tick) begin
                        samples = samples + 1;
                        delta = 2*cycle - period;
                        if (delta < 0) delta = -delta;
                        if (delta > worst) worst = delta;
                    end
                end
                if (samples != 1) errors = errors + 1;
            end
            $display("period=%0d jump=%0d jitter=%0d bad=%0d worst=%0.1f",
                     period, jump, jitter, errors, worst/2.0);
            if (period == 64 && jitter == 0 && (errors || worst)) $fatal;
        end
    end
endmodule

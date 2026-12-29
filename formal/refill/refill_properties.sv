// One enabled PE, manual host writes. A step represents delivery of a
// transaction, abstracting the transport delay and the instruction decoder.
module refill_properties(input wire clk, write, branch, input wire [7:0] offset);
    reg active = 0;
    reg [10:0] state = 0;
    reg owner = 0, full = 0, half = 0;
    wire [40:0] command;
    wire [6:0] fence;
    wire [2:0] index = state[6:4];
    wire send = command[38];
    wire [3:0] addr = command[22:19];
    wire parked = fence[6];
    wire consume = full && half != owner;

    temporal_pagewriter writer(
        .rst_n(active), .running(active), .write(write), .offset(offset),
        .data(8'd1), .status(fence[6:3]), .site(state[3:0]), .index(index),
        .autofill(state[7]), .waiting(state[8]), .fault(state[9]), .armed(state[10]),
        .grant(1'b0), .response(1'b0), .payload(8'b0), .start_read(1'b0),
        .bad_range(1'b0), .done(1'b0), .result(command));
    temporal_pagefence guard(
        .run(active), .mode(1'b1), .half(half), .owner(owner), .full(full),
        .strobe(send), .offset(addr), .result(fence));

    reg saw_fault = 0;
    always @(posedge clk) begin
        active <= 1;
        state <= command[10:0];
        {full, owner} <= fence[1:0];
        if (active && !parked && !consume && branch) half <= !half;
        if (state[9]) saw_fault <= 1;

        assert(index <= 4);
        assert(send == fence[2]);
        if (send) begin
            assert(!full && !state[9] && state[10]);
            assert(addr == (owner ? 0 : 5) + index);
            assert(write && offset == 8'h61 + index);
        end
        assert(fence[0] == (owner ^ consume));
        assert(fence[1] == ((full && !consume) || (send && index == 4)));
        assert(parked == (half != owner && !full));

        prefetch: cover(full && half == owner);
        wait_partial: cover(parked && index == 4);
        lower_to_upper: cover(consume && !owner);
        upper_to_lower: cover(consume && owner);
        reject_full: cover(full && state[9]);
        recover: cover(saw_fault && send && index == 4);
    end
endmodule

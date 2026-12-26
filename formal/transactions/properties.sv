// Independent transaction scoreboard. Memory may stall indefinitely.
// One response per accepted read, at least one cycle later.
module properties(
    input wire clk, cancel, offer, ready, rvalid, launch, retry, commit,
    input wire [10:0] key,
    input wire [7:0] rdata
);
    reg rst_n = 0;
    wire accept, req, issue, consume;
    wire [10:0] addr;
    wire [7:0] data;
    reply dut(.*);

    localparam IDLE=0, REQUEST=1, WAITING=2, BUFFERED=3, SENDING=4,
               DRAIN=5, FINISH=6;
    reg [2:0] state = IDLE;
    reg [10:0] expected_addr;
    reg [7:0] expected_data;
    reg retried = 0, drained = 0;
    wire pending = state == WAITING || state == DRAIN;
    wire enabled = rst_n && !cancel;

    always @(posedge clk) begin
        rst_n <= 1;
        assume(!rvalid || pending);
        assert(accept == (enabled && offer && state == IDLE));
        assert(req == (enabled && state == REQUEST));
        if (req) assert(addr == expected_addr);
        if (state == BUFFERED || state == SENDING) assert(data == expected_data);
        assert(issue == (enabled && state == BUFFERED && launch && !retry));
        assert(consume == (enabled && state == SENDING && commit && !retry));

        if (!enabled) begin
            state <= pending && !rvalid ? DRAIN : IDLE;
            retried <= 0;
        end else case (state)
            IDLE: if (offer) begin
                expected_addr <= key;
                state <= REQUEST;
                retried <= 0;
            end
            REQUEST: if (ready) state <= WAITING;
            WAITING: if (rvalid) begin
                expected_data <= rdata;
                state <= BUFFERED;
            end
            BUFFERED: if (launch && !retry) state <= SENDING;
            SENDING: if (retry) begin
                retried <= 1;
                state <= BUFFERED;
            end else if (commit) state <= FINISH;
            FINISH: state <= IDLE;
            DRAIN: if (rvalid) state <= IDLE;
        endcase

        if (state == DRAIN && rvalid) drained <= 1;
        cover(drained && retried && consume);
        cover(cancel && rvalid && state == WAITING);
        cover(commit && retry && state == SENDING && enabled);
    end
endmodule

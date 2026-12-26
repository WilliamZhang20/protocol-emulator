// Independent two-entry shift queue, checked against the production ring.
// The memory supplies arbitrary bytes, in issue order, with arbitrary stalls.
module reader_properties(
    input wire clk, enable, start, consume, ready, rvalid,
    input wire [10:0] base, length,
    input wire [7:0] rdata
);
    reg rst_n = 0;
    wire req, valid, active, done, error;
    wire [10:0] addr;
    wire [7:0] data;
    wire [1:0] queued, outstanding;
    stream_reader dut(.*);

    reg [1:0] pending = 0, size = 0;
    reg [7:0] head, second;
    reg bank;
    wire issue = req && ready;
    wire pop = valid && consume;
    wire push = active && rvalid;
    wire [2:0] used = {1'b0, size} + pending;

    always @(posedge clk) begin
        rst_n <= 1;
        assume(!rvalid || pending != 0);
        if (rst_n) begin
            assert(used <= 2);
            assert(outstanding == pending && queued == size);
            assert(valid == (enable && size != 0));
            if (valid) assert(data == head);
            if (req) begin
                assert(enable && active && used < 2);
                if (pending != 0) assert(addr[10] == bank);
            end
            if (issue) bank <= addr[10];
            pending <= pending + issue - rvalid;
            if (!enable) size <= 0;
            else begin
                size <= size + push - pop;
                if (pop) head <= second;
                if (push) begin
                    if (size == pop) head <= rdata;
                    else second <= rdata;
                end
            end
            cover(push && pop && enable);
            cover(size == 2 && !consume && enable);
            cover(!enable && pending == 2 && rvalid);
            cover(issue && addr == 1024 && $past(active && addr == 1024 && pending != 0));
        end
    end
endmodule

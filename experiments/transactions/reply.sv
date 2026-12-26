// One request per transaction. A retry reuses the FIFO head. Cancellation
// disarms the reader and blocks new keys until any late return drains.
module reply(
    input wire clk, rst_n, cancel,
    input wire offer,
    input wire [10:0] key,
    output wire accept,
    output wire req,
    output wire [10:0] addr,
    input wire ready, rvalid,
    input wire [7:0] rdata,
    input wire launch, retry, commit,
    output wire issue, consume,
    output wire [7:0] data
);
    wire enabled = rst_n && !cancel;
    wire active, valid;
    wire [1:0] outstanding;
    assign accept = enabled && offer && !active && outstanding == 0;

    stream_reader reader(
        .clk(clk), .rst_n(rst_n), .enable(enabled), .start(accept),
        .base(key), .length(11'd1), .active(active), .outstanding(outstanding),
        .req(req), .ready(ready), .addr(addr), .rvalid(rvalid), .rdata(rdata),
        .valid(valid), .consume(consume), .data(data)
    );

    replay guard(
        .clk(clk), .enabled(enabled), .valid(valid), .launch(launch),
        .retry(retry), .commit(commit), .issue(issue), .consume(consume)
    );
endmodule

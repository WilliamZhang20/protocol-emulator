// One existing client belongs to the reply path. The other four may
// contend on every cycle. The bank stays enabled and TX is always ready.
module deadline(input wire clk, offer, input wire [3:0] competitors, writes);
    reg rst_n = 0;
    wire [4:0] grants, responses;
    wire req, accept, issue;
    wire [7:0] rdata;
    stream_bank #(.CLIENTS(5)) bank(
        .clk(clk), .rst_n(rst_n), .enable(1'b1),
        .req({competitors, req}), .we({writes, 1'b0}), .addr(50'd0), .wdata(40'd0),
        .ready(grants), .rvalid(responses), .rdata(rdata)
    );
    reply lookup(
        .clk(clk), .rst_n(rst_n), .offer(offer), .key(11'd0),
        .accept(accept), .req(req), .ready(grants[0]),
        .rvalid(responses[0]), .rdata(rdata),
        .launch(1'b1), .cancel(1'b0), .retry(1'b0), .commit(1'b1), .issue(issue)
    );

    reg [3:0] age = 0;
    always @(posedge clk) begin
        rst_n <= 1;
        if (accept) begin
            assert(age == 0);
            age <= 1;
        end else if (issue) begin
            assert(age >= 4 && age <= 8);
            age <= 0;
        end else if (age != 0) begin
            assert(age < 8);
            age <= age + 1'b1;
        end
        cover(issue && age == 4);
        cover(issue && age == 8);
    end
endmodule

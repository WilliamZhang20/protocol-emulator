// Fixed routing only. Exercise the real sink mux, parameter writes, frame
// controller and replay logic with arbitrary launch, shift and abort timing.
module cell_config #(parameter KIND = 2)(
    input wire strobe, sel, rn, input wire [5:0] byte_, input wire [7:0] data,
    output wire [511:0] cc
);
    assign cc = {296'd0, 6'd4, 6'd0, 6'd3, 6'd2, 192'd0};
endmodule

module tile_properties(input wire clk, start, shift, abort, valid,
                       input wire [7:0] data);
    reg [2:0] phase = 0;
    wire running = phase == 5;
    reg [15:0] param;
    always @* case (phase)
        1: param = 16'h0007; // eight bits, LSB first
        2: param = 16'h0002; // shift sink
        3: param = 16'h0801; // auto pull, start sink
        4: param = 16'h4180; // replay, abort sink
        default: param = 0;
    endcase

    wire pop;
    wire [3:0] locals;
    tile_shifter #(.BYTE_ONLY(1)) dut(
        .clk(clk), .rst_n(phase != 0), .loaded(phase != 0), .run(running),
        .param_here(!running), .param_addr(phase), .param_data(param),
        .cfg_strobe(1'b0), .cfg_sel(1'b0), .cfg_rn(1'b1), .cfg_byte(6'd0),
        .cfg_data(8'd0), .source({57'd0, abort, shift, start}), .narrow(1'b0),
        .locals(locals), .seen_clear(1'b0), .is_tx(1'b1), .is_rx(1'b0),
        .wn_tx_valid(valid), .wn_tx({1'b0, data}), .tx_req(pop),
        .wn_rx_ready(1'b0), .rx_pop(1'b0), .crc_tail(1'b0), .crc_ok(1'b0)
    );

    reg [3:0] left = 0;
    reg [7:0] head;
    reg reserved = 0, interrupted = 0;
    always @(posedge clk) begin
        if (!running) phase <= phase + 1'b1;
        else begin
            // The upstream FIFO must hold its head through an abort.
            if (reserved) assume(valid && data == head);
            assert(locals[3] == (left != 0));
            assert(pop == (left == 1 && shift && !abort));
            if (left != 0) assert(locals[2] == head[8-left]);
            if (abort) begin
                left <= 0;
                if (left == 1 && shift) interrupted <= 1;
            end else if (left == 0 && start && valid) begin
                left <= 8;
                head <= data;
                reserved <= 1;
            end else if (left != 0 && shift) begin
                left <= left - 1'b1;
                if (left == 1) reserved <= 0;
            end
            cover(interrupted && pop);
        end
    end
endmodule

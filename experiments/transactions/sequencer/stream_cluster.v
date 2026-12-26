// One independent reader and writer attachment per local group.
// Place the adapter at the center site. Only its neighbor links fan out.
module stream_cluster #(parameter ID=0, parameter COUNT=3)(
  input wire clk, rst_n, run, loaded, cfg_strobe, cfg_rn,
  input wire [10:0] cfg_addr, input wire [7:0] cfg_data,
  input wire param_we, input wire [3:0] param_cell,
  input wire [2:0] param_addr, input wire [15:0] param_data,
  input wire dma_tx, dma_rx, tx_valid, rx_ready,
  input wire [8:0] tx_data,
  output wire take, push, output wire [9:0] rx_data,
  input wire pop, output reg full, over, held_full,
  output reg [7:0] hold_byte,
  input wire [COUNT-1:0] requests, busy,
  input wire [11*COUNT-1:0] replies,
  output wire rx_busy,
  output wire [COUNT-1:0] grants, accepts,
  output wire [8:0] send
);
  wire [7:0] select;
  config_block #(.BASE(64*ID+28), .MASK(COUNT==1 ? 8'h00 :
      COUNT==2 ? 8'h14 : 8'h3c)) routes(
    .strobe(cfg_strobe), .rn(cfg_rn), .addr(cfg_addr), .data(cfg_data), .q(select));
  wire [1:0] tx = select[3:2], rx = select[5:4];
  reg [7:0] held;
  wire valid = dma_tx ? tx_valid : held_full;
  assign send = dma_tx ? tx_data : {1'b0,held};
  wire [10:0] response [0:3];
  wire [3:0] active, want;
  for (genvar i=0; i<4; i=i+1) begin: member
    if (i<COUNT) begin: present
      assign grants[i] = tx==i && valid;
      assign accepts[i] = rx==i && (dma_rx ? rx_ready : 1'b1);
      assign response[i] = replies[11*i+:11];
      assign active[i] = busy[i];
      assign want[i] = requests[i];
    end else begin: absent
      assign response[i] = 0;
      assign active[i] = 0;
      assign want[i] = 0;
    end
  end
  assign take = want[tx];
  assign {push,rx_data} = response[rx];
  assign rx_busy = active[rx];

  // Compatibility mailboxes. Only the selected host stream uses them.
  always @(posedge clk) begin
    if (!rst_n || !run) begin
      held_full <= 0;
      full <= 0;
      over <= 0;
    end else begin
      if (loaded && param_we && param_cell==ID && param_addr==7) begin
        held <= param_data[7:0];
        held_full <= 1;
      end else if (!dma_tx && take) held_full <= 0;
      if (!dma_rx && push) begin
        if (full && !pop) over <= 1;
        else hold_byte <= rx_data[7:0];
        full <= 1;
      end else if (pop) full <= 0;
    end
  end
endmodule

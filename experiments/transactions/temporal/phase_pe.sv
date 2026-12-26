`default_nettype none
// ROLE 0 timer, 1 serializer, 2 flexible. SPLIT is an area control.
// Byte strobes use the same disarmed configuration protocol as GRID15.
module phase_pe #(
  parameter integer ROLE=2, DEPTH=4, parameter bit SPLIT=0,
  parameter integer PW=DEPTH==1 ? 1 : $clog2(DEPTH)
)(
  input wire clk, rst_n, run,
  input wire cfg_rn, cfg_strobe, input wire [5:0] cfg_addr, input wire [7:0] cfg_data,
  input wire param_we, input wire [15:0] param_data,
  input wire [5:0] events, input wire clear, din, sample,
  input wire tx_valid, input wire [15:0] tx_data, input wire rx_ready,
  output wire tx_ready, serial,
  output reg [15:0] rx_data, output reg rx_valid, fault,
  output reg [3:0] pulse, output reg level, active,
  output wire near_limit, output wire [3:0] pc_out
);
  localparam [2:0] WAIT_EVT=0, DELAY=1, COUNT=2, STREAK=3,
                   CLOCK=4, TIMEOUT=5, SHIFT=6, XFER=7;
  wire [24*DEPTH-1:0] code;
  wire [47:0] constants;
  config_block #(.BYTES(3*DEPTH)) instructions(
    .strobe(cfg_strobe && !run),.addr({5'd0,cfg_addr}),.data(cfg_data),.rn(cfg_rn),.q(code));
  config_block #(.BASE(48),.BYTES(6)) operands(
    .strobe(cfg_strobe && !run),.addr({5'd0,cfg_addr}),.data(cfg_data),.rn(cfg_rn),.q(constants));
  reg [15:0] live;
  always @(posedge clk)
    if (!rst_n) live <= 0;
    else if (param_we) live <= param_data;
  reg [PW-1:0] pc;
  assign pc_out = {{(4-PW){1'b0}},pc};
  wire [23:0] ins = DEPTH==1 ? code[23:0] : code[pc*24+:24];
  wire [2:0] op=ins[23:21];
  wire [7:0] ev={events,2'b10};
  wire launch=ev[ins[20:18]], step=ev[ins[17:15]], pred=ev[ins[14:12]];
  wire [PW-1:0] dest=DEPTH==1 ? 0 : pred ? ins[8+:PW] : ins[4+:PW];
  wire [63:0] parameters={live,constants};
  wire [15:0] arg=parameters[ins[3:2]*16+:16];
  wire [3:0] tag=4'b0001 << ins[1:0];
  wire frame=ROLE!=0 && (op==SHIFT || op==XFER);
  wire timed=ROLE!=1 && op!=WAIT_EVT && op<SHIFT;
  wire counter=op==COUNT || op==STREAK;
  // The same 16 flip-flops hold remaining time or the outbound shift word.
  reg [15:0] work;
  reg [15:0] separate_tx;
  wire [15:0] tx=SPLIT ? separate_tx : work;
  reg [15:0] receive;
  reg [4:0] bits_left;
  reg [7:0] divider;
  reg [15:0] format;
  wire [7:0] pace=format[15:8];
  reg lead;
  wire beat=pace!=0 ? divider==1 : step;
  wire advance=beat && !lead;
  wire capture=op==XFER ? sample : advance;
  wire [15:0] sampled=capture ? {receive[14:0],din} : receive;
  wire last=frame && active && advance && bits_left==1;
  wire room=!rx_valid || rx_ready;
  // SHIFT is receive-only. XFER takes one prefetched word on launch.
  // Never stretch a bit already on the wire for downstream backpressure.
  assign tx_ready=run && rst_n && !clear && frame && op==XFER && launch &&
                  (!active || (last && dest==pc)) && room;
  assign serial=frame && active ? tx[15] : 1'b1;
  assign near_limit=timed && counter && (level || (active && work==1));
  // A CLOCK-to-CLOCK transition starts the next interval without a fetch edge.
  reg entering;
  wire [15:0] count_from=(active && !entering) ? work : arg;
  // The clock descriptor uses P1 for period and P2 for phase. Sample
  // is a routed phase correction request in timer mode.
  wire [16:0] phase={1'b0,constants[47:32]};
  wire [16:0] period={1'b0,constants[31:16]};
  wire [16:0] correction={1'b0,count_from} > phase+(period>>1) ? phase+period : phase;
  wire [15:0] corrected=correction[16] ? 16'hffff : correction==0 ? 16'd1 : correction[15:0];
  wire [15:0] dec=count_from-1'b1;
  always @(posedge clk) begin
    pulse<=0;
    entering<=0;
    if (!rst_n || !run) begin
      pc<=0; work<=0; active<=0; level<=rst_n && counter && arg==0; rx_valid<=0; fault<=0;
      separate_tx<=0; receive<=0; rx_data<=0; bits_left<=0; divider<=0; format<=0; lead<=0;
    end else begin
      if (rx_ready) rx_valid<=0;
      if (clear) begin
        active<=0; level<=counter && arg==0; work<=0; pc<=0;
      end else if (op==WAIT_EVT) begin
        if (launch) begin pc<=dest; pulse<=tag; end
      end else if (frame) begin
        if (active) begin
          receive<=sampled;
          if (beat) lead<=0;
          if (pace!=0) divider<=beat ? pace : divider-1'b1;
          if (advance) begin
            if (SPLIT) separate_tx<={tx[14:0],1'b0};
            else work<={tx[14:0],1'b0};
            bits_left<=bits_left-1'b1;
          end
          if (last) begin
            active<=0; pc<=dest; pulse<=tag;
            if (room) begin rx_data<=sampled; rx_valid<=1; end
            else fault<=1;
          end
        end
        if ((!active || (last && dest==pc)) && launch) begin
          if ((op==SHIFT || tx_valid) && room) begin
            active<=1; receive<=0; bits_left<=arg[4:0]; format<=arg;
            lead<=arg[6];
            divider<=arg[5] ? constants[39:32] : arg[15:8];
            if (SPLIT) separate_tx<=tx_data;
            else work<=tx_data;
          end else if (op==SHIFT) fault<=1;
        end
      end else if (timed) begin
        if (counter) begin
          if (param_we && ins[3:2]==3) begin
            active<=1; work<=param_data; level<=param_data==0;
          end else if (active || launch) begin
            active<=1;
            if (!active) begin work<=arg; level<=arg==0; end
            if (step && op==STREAK && !din) begin work<=arg; level<=arg==0; end
            else if (step && count_from!=0) begin
              work<=dec;
              if (count_from==1) begin
                level<=1; pulse<=tag; pc<=dest;
                if (dest!=pc) begin active<=0; level<=0; end
              end
            end
          end
        end else if (op==TIMEOUT && pred && (active || launch)) begin
          pc<=dest; active<=0; pulse<=tag;
        end else if (!active && !(entering && op==CLOCK)) begin
          if (launch) begin active<=1; work<=arg; end
        end else if (step) begin
          active<=1; work<=dec;
          if (count_from==1) begin
            pc<=dest; active<=0; pulse<=tag;
            if (op==CLOCK) begin
              level<=!level;
              if (dest!=pc) entering<=!(sample);
            end
            if (dest==pc && (op==CLOCK || (op==DELAY && launch))) begin
              active<=1; work<=arg;
              if (op==DELAY && ins[20:18]!=1) pulse<=0;
            end
          end
          if (op==CLOCK && sample) begin work<=corrected; active<=1; end
        end else if (entering && op==CLOCK) begin
          active<=1; work<=arg;
        end
      end
    end
  end
endmodule
`default_nettype wire

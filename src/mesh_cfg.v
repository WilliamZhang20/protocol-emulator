`default_nettype none
// Configuration storage for the mesh on a chip (FABRIC_REORG.md step 6.2).
// The compiler's configuration vector (mesh.v layout, `compiled/*.hex`) is
// written a byte at a time: byte b holds vector bits [8b, 8b+8). Only the
// bits the mesh can read are stored; the rest read 0:
//   - track and sink selectors of context 0, and of contexts 1-3 only in a
//     cell with 4 contexts (CTX4); transition rows only with 4 contexts;
//   - the tile field up to its kind's width (io 52, timer 64, shifter 96,
//     crc 128, counter 48, logic 144 bits; a logic cell also
//     stores the tracks of contexts 1-3 and its transition rows: its LUTs);
//   - the word network's 117 bits.
//
// LATCH=1: one latch per stored bit (cfg_latch), as an FPGA holds its
// configuration (LATCH=0: a flop with an enable per bit, the same staged
// write, for comparison in the physical flow):
// a flop with a write enable costs 67 um^2 per bit in this library (no flop
// without reset, no clock gate), a reset latch 27. A write is staged so
// every latch enable is glitch-free by construction:
//   clock 0  the write's byte address and data are registered (busy rises);
//   clock 1  `strobe` rises: the enable of exactly that byte's latches is
//            strobe AND a decode of the address registered a clock earlier;
//   clock 2  `strobe` falls (the latches close on the data, still held);
//   clock 3  busy falls: the next write may change address and data.
// The host (mesh_host) holds a write while busy. Storage is cleared by
// reset and by `clear` (registered first), and the host writes it only
// while the mesh is held, so the mesh loads its tile registers from a
// complete configuration when the hold is released.
module mesh_cfg #(parameter ROWS=3, COLS=5,
  parameter [2*ROWS*COLS-1:0] KINDS=30'd287029521,
  parameter [ROWS*COLS-1:0] CTX4=15'd10570,
  parameter [ROWS*COLS-1:0] CNT=0,
  parameter [ROWS*COLS-1:0] LOGIC=0,
  parameter [ROWS*COLS-1:0] NONE=0,   // switch-only cells: tracks only
  parameter ACTOR=0,        // logic cells with the control-actor mode: sinks 6-7 stored (mesh.v)
  parameter DSLOTS=0,       // ctx_switch split: a contexted cell stores context 0 and DSLOTS slots
  parameter [3:0] CTX_TRACKS=4'b1111, // with DSLOTS=0: tracks stored per context
  parameter OVL=0,          // mesh GROUP=2: sinks up to 6 bits, no track fields, wire selectors after the word network
  parameter PE_HELD=0,      // shifter and CRC registers live in the PE (mesh PE_HELD): their tile fields are not stored
  parameter CELL_BITS=512, WNET_BITS=128,
  parameter CFG_BITS=ROWS*COLS*CELL_BITS+WNET_BITS,
  parameter ABITS=10,
  parameter LATCH=1)(       // 1: a reset latch per bit; 0: a flop with an enable per bit
  input wire clk, rst_n, clear,
  input wire we, input wire [ABITS-1:0] addr, input wire [7:0] data,
  output wire busy,
  output wire [CFG_BITS-1:0] cfg);
  localparam N=ROWS*COLS, IO=0, TIMER=1, SHIFTER=2, CRC=3, COUNTER=4;
  localparam NBYTES=(CFG_BITS+7)/8;

  // Is vector bit i read by the mesh? (Pure: parameters and its argument.)
  function used(input integer i);
    integer c, o, k, width;
    begin
      if(i >= N*CELL_BITS+WNET_BITS) used = OVL != 0;            // GROUP=2 wire selectors
      else if(i >= N*CELL_BITS) used = i - N*CELL_BITS < 117;
      else begin
        c = i / CELL_BITS; o = i % CELL_BITS;
        k = LOGIC[c] ? 5 : CNT[c] ? COUNTER : {30'd0, KINDS[2*c+:2]};
        width = k==IO ? 52 : k==TIMER ? 64 : k==SHIFTER ? 96 : k==CRC ? 128 : k==COUNTER ? 48 : 144;
        if(OVL != 0 && o < 48) used = 0;                          // GROUP=2: no per-cell track field
        else if(OVL != 0 && o >= 192 && o < 312) used = o - 192 < (LOGIC[c] && ACTOR != 0 ? 48 : 36); // 6-bit sinks
        else if(NONE[c])      used = o < 48;                            // a switch-only cell: context 0's tracks
        else if(LOGIC[c]) used = o < 192 || o - 192 < (ACTOR != 0 ? 40 : 30) || o >= 312; // a logic cell's LUTs use the
                                                                    // tracks of contexts 1-3 and transitions
        else if(o < 192) used = o < 48 || (CTX4[c] && (DSLOTS == 0 ? CTX_TRACKS[(o % 12) / 3] : o - 48 < 20*DSLOTS)); // tracks: 48 bits per context (CTX_TRACKS), or slots
        else if(o < 312) used = (CTX4[c] && DSLOTS == 0) || o - 192 < 30; // sinks: 30 bits per context, or context 0
        else if(o < 368) used = CTX4[c];                           // transitions
        else if(PE_HELD && k==SHIFTER) used = 0;                  // held in the shifter's registers
        else if(PE_HELD && k==CRC) used = o==368+16*6+6 || o==368+16*6+7 || o==368+16*6+10; // the link and word-port select
        else             used = o - 368 < width;                   // tile
      end
    end
  endfunction
  function byte_used(input integer b);
    integer j;
    begin
      byte_used = 0;
      for(j=0;j<8;j=j+1) if(8*b+j < CFG_BITS && used(8*b+j)) byte_used = 1;
    end
  endfunction

  reg [ABITS-1:0] a_q; reg [7:0] d_q; reg staged, strobe, settle, clr_q;
  always @(posedge clk)
    if(!rst_n) begin a_q<=0; d_q<=0; staged<=0; strobe<=0; settle<=0; clr_q<=0; end
    else begin
      clr_q <= clear;
      if(we && !busy) begin a_q<=addr; d_q<=data; end
      staged <= we && !busy;
      strobe <= staged;
      settle <= strobe;
    end
  assign busy = staged || strobe || settle;
  wire rn = rst_n && !clr_q;

  genvar b, j;
  generate for(b=0;b<NBYTES;b=b+1) begin: by
    if(byte_used(b)) begin: s
      wire en = strobe && a_q == b;
      for(j=0;j<8;j=j+1) begin: bit_
        if(8*b+j < CFG_BITS) begin: in_range
          if(used(8*b+j) && LATCH) begin: l
            cfg_latch q(.d(d_q[j]), .en(en), .rn(rn), .q(cfg[8*b+j]));
          end else if(used(8*b+j)) begin: f
            reg q;
            always @(posedge clk) if(!rn) q<=1'b0; else if(en) q<=d_q[j];
            assign cfg[8*b+j]=q;
          end else begin: z
            assign cfg[8*b+j]=1'b0;
          end
        end
      end
    end else begin: z
      for(j=0;j<8;j=j+1) begin: bit_
        if(8*b+j < CFG_BITS) begin: in_range
          assign cfg[8*b+j]=1'b0;
        end
      end
    end
  end endgenerate
endmodule

// One configuration bit: the IHP reset latch in synthesis, its behaviour in
// simulation (transparent while en, cleared while !rn).
module cfg_latch(input wire d, en, rn, output wire q);
`ifdef SYNTHESIS
  sg13cmos5l_dlhrq_1 u(.D(d), .GATE(en), .RESET_B(rn), .Q(q));
`else
  reg l;
  /* verilator lint_off LATCH */
  always @* if(!rn) l = 1'b0; else if(en) l = d;
  /* verilator lint_on LATCH */
  assign q = l;
`endif
endmodule
`default_nettype wire

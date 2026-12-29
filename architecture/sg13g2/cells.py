"""SG13G2 bindings. Instance names also identify physical placement anchors."""
from pathlib import Path

HERE = Path(__file__).parent
SRAM = 'RM_IHPSG13_1P_1024x8_c2_bm_bist'
BUFFERS = {
    'fabric_tap': ('fabric_tap_cell', 1),
    'switch_track_buf': ('switch_track_cell', 1),
    'sram_pin_buf': ('sram_pin_cell', 4),
}


def primitive(name, ports, synthesis, simulation):
    return f"""`default_nettype none
module {name}({ports});
`ifdef SYNTHESIS
  {synthesis}
`else
  {simulation}
`endif
endmodule
`default_nettype wire"""


def bindings():
    ports = 'input wire a, output wire x'
    for name, (instance, size) in BUFFERS.items():
        gate = f'(* keep *) sg13cmos5l_buf_{size} {instance}(.A(a), .X(x));'
        yield name, primitive(name, ports, gate, 'assign x = a;')

    yield 'sram_pin_dly', primitive('sram_pin_dly', ports, """wire [8:0] t;
  assign t[0] = a;
  for (genvar i = 0; i < 8; i = i + 1) begin: g
    (* keep *) sg13cmos5l_dlygate4sd3_1 d(.A(t[i]), .X(t[i+1]));
  end
  assign x = t[8];""", 'assign x = a;')

    yield 'sram_pin_ff', primitive(
        'sram_pin_ff', 'input wire clk, d, output wire q',
        "(* keep *) sg13cmos5l_dfrbpq_1 sram_pin_cell(.CLK(clk), .D(d), .RESET_B(1'b1), .Q(q));",
        "reg r;\n  always @(posedge clk) r <= d;\n  assign q = r;")

    yield 'config_latch', primitive(
        'config_latch', 'input wire d, en, rn, output wire q',
        'sg13cmos5l_dlhrq_1 u(.D(d), .GATE(en), .RESET_B(rn), .Q(q));',
        """reg l;
  /* verilator lint_off LATCH */
  always @* if (!rn) l = 1'b0; else if (en) l = d;
  /* verilator lint_on LATCH */
  assign q = l;""")

    # Both the black box and its instance use the same pin list.
    pins = {'CLK': 'sram_clk', 'MEN': 'men', 'WEN': 'wen', 'REN': 'ren',
            'ADDR': 'addr', 'DIN': 'din', 'DLY': "1'b1", 'DOUT': 'dout', 'BM': 'write_mask'}
    widths = {'ADDR': 10, 'DIN': 8, 'DOUT': 8, 'BM': 8}
    for name in ('CLK', 'EN', 'MEN', 'WEN', 'REN', 'ADDR', 'DIN', 'BM'):
        pins['BIST_'+name] = f"{widths.get(name,1)}'b0"
    decl, connections = [], []
    for name, value in pins.items():
        direction = 'output' if name == 'DOUT' else 'input'
        width = widths.get(name.removeprefix('BIST_'), 1)
        vector = f'[{width-1}:0] ' if width > 1 else ''
        decl.append(f'{direction} {vector}A_{name}')
        connections.append(f'.A_{name}({value})')
    yield SRAM, f'module {SRAM}(\n    ' + ',\n    '.join(decl) + '\n);\nendmodule'
    instance = f'(* keep *) {SRAM} sram (\n    ' + ',\n    '.join(connections) + '\n  );'
    yield 'sram_wrapper', (HERE/'sram.v.in').read_text().replace('@MACRO@', instance)

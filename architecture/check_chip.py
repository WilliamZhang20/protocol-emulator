"""Prove chip pad and switch composition against production Verilog."""
from pathlib import Path
import os
import subprocess
import tempfile

from peak import family

from architecture.grid.network import network
from architecture.peak_lower import lower
from architecture.io.pads import pads

ROOT = Path(__file__).resolve().parents[1]


def reference():
    mesh = (ROOT / 'src/mesh.v').read_text()
    def section(start, end):
        i = mesh.index(start)
        return mesh[i:mesh.index(end, i)]

    # Replace configuration flops with arbitrary input bits, retaining the
    # production addresses, masks, owner lookup, direction and lane logic.
    loop = section('  // Bundles E/W/N/S.', '`else')
    loop = loop.replace(section('    config_block #(.BASE(BASE), .BYTES(SIZE)', '    wire [2:0] east'),
                        '    assign sel = switches[(BASE-1026)*8 +: SIZE*8] & PRESENT & ~HORIZ;\n')
    block = section('      config_block #(.BASE(64*ID), .BYTES(4)', '    end else assign inject')
    mask = block.split('.MASK(')[1].split(')) config_')[0]
    loop = loop.replace(block, f'      assign inject = inserts[32*ID +: 32] & ({mask});\n')
    return """
module reference(input [59:0] taps, input [2:0] events, input [44:0] extras,
                 input [631:0] switches, input [479:0] inserts, output [209:0] result);
  localparam LOGIC=0, TIMER=1, SHIFTER=2, SLOT6_KIND=SHIFTER;
  wire [3:0] local_tap [0:14];
  wire [13:0] incoming [0:14];
  wire [59:0] cells_source [0:14];
  wire [11:0] row_events [0:2];
  wire [2:0] word_events=events;
  wire [14:0] crc_emit, crc_bit, crc_absorb;
  genvar sg, ss;
""" + section('  function integer kind(', '  // ---') + section(
        '  function integer owner(', '  // T') + section(
        '  localparam AUX_SITE', '  localparam AUX_W') + """
  wire [2:0] crc_outputs=extras[3*CRC_SITE +: 3], aux_outputs=extras[3*AUX_SITE +: 3];
  generate for (sg=0; sg<15; sg=sg+1) begin
    localparam C=owner(sg);
    assign local_tap[C]=taps[4*C +: 4];
    assign {crc_emit[C],crc_bit[C],crc_absorb[C]}=extras[3*sg +: 3];
  end endgenerate
  assign result=links;
""" + loop + '\nendmodule\n'


def pad_reference():
    project = (ROOT / 'src/project.v').read_text()
    logic = project[project.index('  wire [7:0]   chip_oe'):project.index('  wire [3:0]   split_out')]
    return """
module reference(input [7:0] bb_oe, bb_od, bb_val, pad_oe, pad_out,
                 output [15:0] result);
""" + logic + """
  assign result = {chip_out,chip_oe};
endmodule
"""


def prove(model, rtl):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        (path/'reference.v').write_text(rtl)
        lower(model, 'implementation', path/'implementation')
        subprocess.run([os.environ.get('YOSYS', 'yosys'), '-q', '-p', f"""
            read_verilog -sv -nosynthesis src/grid_track.v src/switch_track_buf.v {path}/reference.v {path}/implementation.v
            proc; memory; flatten reference; opt_clean
            miter -equiv -flatten reference implementation compare
            hierarchy -check -top compare; opt; techmap; opt; abc -g AND; opt
            sat -verify -prove trigger 0 compare
        """], check=True)


def main():
    py = family.PyFamily()
    model = network(py)
    # A stream event travels east through switches 0 and 1, then south at 2.
    result = model()(*(kind(value) for kind, value in zip(model.input_t.field_dict.values(),
                       (0, 1, 0, 5 | (5 << 32) | (5 << 96), 0))))
    assert int(result) == 1 | (1 << 14) | (1 << 38)
    prove(pads, pad_reference())
    print('PASS chip pad ownership and open-drain release')
    prove(network, reference())
    print('PASS all GRID15 links for arbitrary producers and configuration')


if __name__ == '__main__':
    main()

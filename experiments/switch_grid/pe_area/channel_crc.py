"""Generate the experimental 15-switch / five-shifter channel CRC chip."""
from pathlib import Path
import argparse
import feedback
from mixed_shifters import change
from edge_study import build, ROOT


def replace_region(s, start, stop, text):
    a = s.index(start)
    b = s.index(stop, a)
    return s[:a] + text + s[b:]


def channel(mesh, fifth=True):
    original = mesh
    if fifth:
        mesh = change(mesh, '6:                    kind = CRC;', '6:                    kind = SHIFTER;')
    mesh = change(mesh, '  wire [13:0] incoming [0:14];', '')
    mesh = replace_region(mesh, '  wire [N-1:0] crc_tail', '  // Word network configuration', '''
  wire [13:0] incoming [0:14];
  wire [2:0] crc_outputs;
''')
    mesh = replace_region(mesh, '      // The linked CRC:', '      tile_shifter', '''
      wire [7:0] returns;
      config_block #(.BASE(64*c+4)) return_cfg(
        .strobe(cfg_strobe), .addr(cfg_addr), .data(cfg_data), .rn(cfg_rn), .q(returns));
      wire [15:0] choices = {incoming[c], 2'b10};
      wire tail_in = choices[returns[3:0]];
      wire ok_in = returns[7:4] == 0 || choices[returns[7:4]];
''')
    mesh = replace_region(mesh, '    if (kind(c) == CRC) begin: crc', '  end endgenerate', '')
    mesh = replace_region(mesh, '    // Preserve the old local IDs', '  end endgenerate', '')
    mesh = replace_region(mesh, '    localparam OFFSET = 5*WIDTH', '    sink_mux #(.SINKS(1)) gate', '''
    wire [7:0] gate_cfg;
    config_block #(.BASE(64*WORD_SLOT+8), .MASK(8'h1f)) gate_config(
      .strobe(cfg_strobe), .addr(cfg_addr), .data(cfg_data), .rn(cfg_rn), .q(gate_cfg));
    wire [47:0] gate_sel = {43'd0, gate_cfg[4:0]};
''')
    mesh = change(mesh, '  wire [1:0] crc_result;', '')
    mesh = change(mesh, '  wire [209:0] links /* verilator split_var */;', '''
  wire [209:0] links /* verilator split_var */;
  // CRC taps five signals and injects three. It owns no track or switch.
  localparam CRC_SITE = 7;
  wire [31:0] cb_cfg;
  config_block #(.BASE(64*3+8), .BYTES(4), .MASK(32'h01ffffff)) cb_config(
    .strobe(cfg_strobe), .addr(cfg_addr), .data(cfg_data), .rn(cfg_rn), .q(cb_cfg));
  wire [4:0] ci;
  // A transmitter may also send restart in the same cycle as its three
  // serial events. Tap the northbound channel beside the centre switch.
  sink_mux #(.SINKS(5)) cb_inputs(.sel({23'd0,cb_cfg[24:0]}), .narrow(1'b1),
    .source({cells_source[owner(CRC_SITE)][59:4],links[14*11+6 +: 4]}), .sinks(ci));
  wire [31:0] unused_crc;
  crc_pe shared_crc(
    .clk(clk), .rst_n(rst_n), .enable(run),
    .cfg_we(loaded && param_we && param_cell == 15),
    .cfg_addr(param_addr), .cfg_data(param_data),
    .lines({29'b0,ci[4:3],29'b0,ci[2:0],1'b0}),
    .link_absorb({2{ci[1]}}), .link_bit({2{ci[3]}}), .link_emit({2{ci[2]}}),
    .out(crc_outputs[2]), .tail_out(crc_outputs[1]), .ok(crc_outputs[0]),
    .value(unused_crc));
''')
    mesh = change(mesh, '    assign incoming[ID]={south,north,west,east};', '''
    assign incoming[ID]={south,north,west,east};
    // Insertion muxes on the existing channels. 00 preserves the SB driver.
    wire [31:0] inject;
    if (sg==CRC_SITE || kind(ID)==SHIFTER) begin: cb
      config_block #(.BASE(64*ID), .BYTES(4),
        .MASK(sg==CRC_SITE ? 32'h0fffffff : sg==11 ? 32'h000fffff : 32'h00000fff)) config_(
        .strobe(cfg_strobe), .addr(cfg_addr), .data(cfg_data), .rn(cfg_rn), .q(inject));
    end else assign inject = 0;''')
    mesh = change(mesh, '        switch_track_buf tb(.a(selected),', '''
        wire [2:0] extras = sg==CRC_SITE ? crc_outputs :
          {crc_emit[ID],crc_bit[ID],crc_absorb[ID]};
        wire [3:0] drivers = {extras,selected};
        wire drive = drivers[inject[2*ss +: 2]];
        switch_track_buf tb(.a(drive),''')
    if not fifth:
        # Four-shifter area control. Keep the word port, its status alias
        # and sticky flags exactly as in the production owner map.
        a = original.index('    localparam OFFSET = 5*WIDTH')
        b = original.index('  end endgenerate', a)
        mesh = replace_region(mesh, '    wire [7:0] gate_cfg;', '  end endgenerate',
                              "    wire [1:0] crc_result = {crc_outputs[2],crc_outputs[0]};\n"
                              + original[a:b])
    return mesh


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('liberty', type=Path)
    parser.add_argument('profile', choices=['base', 'byte', 'late'])
    parser.add_argument('--images', type=Path, default=ROOT/'build/grid15/current/cascade')
    parser.add_argument('--control', action='store_true',
                        help='retain four shifters and legacy word status for area attribution')
    args = parser.parse_args()
    name = ('cb4-' if args.control else 'cb-') + args.profile
    # Run the standard profile checks, then specialize a private source copy.
    work = ROOT/'build/edge_study'/name
    build(args.profile, args.images, work)
    mesh = work/'mixed/mesh.v'
    mesh.write_text(channel(mesh.read_text(), not args.control))
    netlist = work/'chip.v'
    area = feedback.map_chip('mixed', args.liberty.resolve(), netlist)
    netlist.write_text(netlist.read_text().replace('\n  wire signed ', '\n  wire '))
    print(name, area)

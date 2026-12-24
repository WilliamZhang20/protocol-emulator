"""Generate isolated GRID15 experiments and map against the production source list."""
import argparse
from pathlib import Path
import shutil
import subprocess
import feedback
import mixed_shifters as mixed
from mixed_shifters import change

ROOT = feedback.ROOT


def links(mesh, external):
    # Bits 13:12 of host shape writes are unused by the production CRC.
    # Keep the two link direction bits (static and runtime) independent.
    fabric = """
  wire [2:0] crc_events;
  reg [1:0] crc_port;
  always @(posedge clk)
    if (!rst_n) crc_port <= 0;
    else if (loaded && param_we && param_cell == 6 && param_addr == 6)
      crc_port <= param_data[13:12];
  wire [3:0] crc_selected;
  crc_switch serial_switch(
    .port(crc_port), .link(crc_link[6]),
    .a({crc_absorb[7],  crc_bit[7],  crc_emit[7]}),
    .b({crc_absorb[9],  crc_bit[9],  crc_emit[9]}),
    .c({crc_absorb[10], crc_bit[10], crc_emit[10]}),
    .d({crc_absorb[13], crc_bit[13], crc_emit[13]}),
    .events(crc_events), .selected(crc_selected));
"""
    # Insert after declarations for strict default_nettype none readers.
    pos = mesh.index('  wire [1:0]   crc_link')
    pos = mesh.index('\n', pos)
    mesh = mesh[:pos] + fabric + mesh[pos:]
    start = mesh.index('      // The linked CRC:')
    stop = mesh.index('      tile_shifter', start)
    mesh = mesh[:start] + """      localparam PORT = c == 7 ? 0 : c == 9 ? 1 : c == 10 ? 2 : 3;
      wire tail_in = crc_selected[PORT] && crc_tail[6];
      wire ok_in = !crc_selected[PORT] || crc_ok[6];
""" + mesh[stop:]
    start = mesh.index('      // Link inputs from')
    stop = mesh.index('      tile_crc tile(', start)
    mesh = mesh[:start] + mesh[stop:]
    start = mesh.index('        .link_absorb({HAS_E')
    stop = mesh.index('        .crc_link(', start)
    mesh = mesh[:start] + """        .link_absorb({crc_events[2], 1'b0}),
        .link_bit({crc_events[1], 1'b0}),
        .link_emit({crc_events[0], 1'b0}),
""" + mesh[stop:]
    if external:
        # Keep the five selectors and local publication at switch 10.
        # Send only the selected bits to a separate top-level mesh instance.
        start = mesh.index('      tile_crc tile(')
        stop = mesh.index('    end else begin: no_crc', start)
        mesh = mesh[:start] + """      cell_config #(.KIND(3)) config_(
        .strobe(cfg_strobe), .sel(cfg_sel), .byte_(cfg_addr[5:0]),
        .data(cfg_data), .rn(cfg_rn), .cc(crc_config));
      assign crc_link[c] = crc_config[470 +: 2];
      sink_mux #(.SINKS(5)) sinks(.sel(crc_config[192 +: 48]),
        .narrow(NARROW), .source(source), .sinks(crc_inputs));
""" + mesh[stop:]
        mesh = change(mesh, '  reg [1:0] crc_port;', """  wire [511:0] crc_config;
  wire [4:0] crc_inputs;
  wire [31:0] unused_crc_value;
  crc_pe shared_crc(
    .clk(clk), .rst_n(rst_n), .enable(run),
    .cfg_we(loaded && param_we && param_cell == 6),
    .cfg_addr(param_addr), .cfg_data(param_data),
    .lines({29'b0, crc_inputs[4:3], 29'b0, crc_inputs[2:0], 1'b0}),
    .link_absorb({crc_events[2], 1'b0}), .link_bit({crc_events[1], 1'b0}),
    .link_emit({crc_events[0], 1'b0}), .out(crc_result[1]),
    .tail_out(crc_tail[6]), .ok(crc_ok[6]), .value(unused_crc_value));
  assign crc_result[0] = crc_ok[6];
  reg [1:0] crc_port;""")
    return mesh + (Path(__file__).with_name('crc_switch.v')).read_text()


def masks(profile):
    # Cells 9, 10 and 13 only. Cell 7 always retains the full interface.
    frame, step, coder, coder2 = {
        'mixed': (0xfff7, 0x0fff, 0x003f, 0),
        'late':  (0xfff7, 0x1fff, 0x003f, 0),
        'wide':  (0xffff, 0x1fff, 0x003f, 0),
        'tails': (0xffff, 0x1fff, 0x7fff, 0x203f),
        'byte':  (0xfff7, 0x1fff, 0xffff, 0x3fff),
    }[profile.split('-')[0]]
    return {1: frame, 2: step, 5: coder, 6: coder2}


def build(profile, images, work=None):
    if work is None:
        work = ROOT/'build/edge_study'/profile
    work.mkdir(parents=True, exist_ok=True)
    feedback.WORK = mixed.WORK = work
    if profile not in ('base', 'uniform', 'external'):
        mixed.MASKS.update(masks(profile))
        mixed.screen(images)
        mixed.generate()
        mixed.prove()
    else:
        (work/'mixed').mkdir(exist_ok=True)
        for file in ('mesh.v', 'tile_shifter.v', 'shifter_pe.v'):
            shutil.copy(ROOT/'src'/file, work/'mixed')
    mesh = work/'mixed/mesh.v'
    if profile.endswith(('uniform', 'external')):
        mesh.write_text(links(mesh.read_text(), profile.endswith('external')))
        check_links(mesh)


def check_links(mesh):
    # Inject the three event vectors at the shifter boundary. Icarus cannot
    # elaborate the PEak shifter, so use its port declaration as a black box.
    stub = mesh.parent/'stub.v'
    shifter = (mesh.parent/'shifter_pe.v').read_text()
    stub.write_text(shifter[:shifter.index(');', shifter.index('module shifter_pe'))+2]
                    + '\nendmodule\n')
    sources = (ROOT/'Makefile').read_text().split('RTL_SOURCES :=', 1)[1].split('\n\n', 1)[0]
    files = [ROOT/f for f in sources.replace(chr(92), '').split()
             if f not in ('src/mesh.v', 'src/shifter_pe.v', 'src/tile_shifter.v')]
    binary = mesh.parent/'links.vvp'
    subprocess.run([feedback.TOOLS/'iverilog', '-g2012', '-DGRID15', '-DLUT_CASCADE',
                    '-s', 'edge_links_tb', '-o', binary, *files, stub, mesh.parent/'tile_shifter.v', mesh,
                    Path(__file__).with_name('edge_links_tb.sv')], check=True)
    subprocess.run([feedback.TOOLS/'vvp', binary], check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('liberty', type=Path)
    parser.add_argument('profile', choices=['base', 'mixed', 'wide', 'late', 'uniform',
                                            'external', 'late-uniform', 'wide-uniform', 'tails-uniform', 'tails',
                                            'byte', 'byte-uniform'])
    parser.add_argument('--images', type=Path, default=ROOT/'build/grid15/current/cascade')
    args = parser.parse_args()
    build(args.profile, args.images)
    netlist = feedback.WORK/'chip.v'
    area = feedback.map_chip('mixed', args.liberty.resolve(), netlist)
    # OpenSTA's structural Verilog reader rejects signed declarations.
    # The mapped netlist has no arithmetic expressions (-noexpr).
    netlist.write_text(netlist.read_text().replace('\n  wire signed ', '\n  wire '))
    print(args.profile, area)

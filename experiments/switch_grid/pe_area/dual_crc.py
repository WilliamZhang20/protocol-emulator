"""Extend a generated GRID15 cb-byte mesh with an independent CRC at switch 3."""
import argparse
from pathlib import Path
from mixed_shifters import change

BLOCK = """
  // T4 owns switch 3. Its timer starts at byte 24, leaving 0..19 free.
  localparam AUX_SITE = 3;
  localparam AUX_W = @WIDTH@;
  wire [19:0] aux_sel;
  wire [23:0] aux_cfg;
  config_block #(.BASE(64*4+4), .BYTES(3), .MASK(24'h0fffff)) aux_inputs_cfg(
    .strobe(cfg_strobe), .addr(cfg_addr), .data(cfg_data), .rn(cfg_rn), .q(aux_cfg));
  assign aux_sel = aux_cfg[19:0];
  wire [3:0] aux_in;
  sink_mux #(.SINKS(4)) aux_inputs(.sel({28'd0,aux_sel}), .narrow(1'b1),
    .source(cells_source[owner(AUX_SITE)]), .sinks(aux_in));
  wire [3*AUX_W-1:0] aux_params;
  config_block #(.BASE(64*4+8), .BYTES(3*AUX_W/8)) aux_param_cfg(
    .strobe(cfg_strobe), .addr(cfg_addr), .data(cfg_data), .rn(cfg_rn), .q(aux_params));
  wire [2:0] aux_outputs;
  crc_aux #(.W(AUX_W)) aux_crc(
    .clk(clk), .rst_n(rst_n), .run(run),
    .restart(aux_in[0]), .absorb(aux_in[1]), .emit(aux_in[2]), .data(aux_in[3]),
    .poly(aux_params[0 +: AUX_W]), .seed(aux_params[AUX_W +: AUX_W]),
    .residue(aux_params[2*AUX_W +: AUX_W]),
    .match(aux_outputs[0]), .raw(aux_outputs[1]), .serial(aux_outputs[2]));
"""


def dual(mesh, width):
    if width not in (16, 32):
        raise ValueError(width)
    if width == 32:
        mesh = change(mesh, 'tile_logic tile(', 'tile_logic #(.PAIRED_LUTS(1)) tile(')
    mesh = change(mesh, '  localparam CRC_SITE = 7;',
                  '  localparam CRC_SITE = 7;\n' + BLOCK.replace('@WIDTH@', str(width)))
    mesh = change(mesh, 'sg==CRC_SITE || kind(ID)', 'sg==CRC_SITE || sg==AUX_SITE || kind(ID)')
    mesh = change(mesh, ".MASK(sg==CRC_SITE ?", ".MASK(sg==AUX_SITE ? 32'h0ff00fff : sg==CRC_SITE ?")
    return change(mesh, 'sg==CRC_SITE ? crc_outputs :',
                  'sg==CRC_SITE ? crc_outputs : sg==AUX_SITE ? aux_outputs :')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mesh', type=Path)
    parser.add_argument('width', type=int, choices=[16,32])
    args = parser.parse_args()
    print(dual(args.mesh.read_text(), args.width))

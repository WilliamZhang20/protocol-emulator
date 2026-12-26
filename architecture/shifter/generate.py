"""Build the standalone Verilog artifact consumed by all RTL flows."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from architecture.peak_build import generate
from architecture.shifter.positions import positions
from architecture.shifter.reservation import reservation


# Host address, name, active width, write expression. Data (0) and the
# host queue (7) have separate update rules and are outside these banks.
BANKS = (
    (1, 'frame', 16, "BYTE_ONLY ? (cfg_data & 16'hfff7) : cfg_data"),
    (2, 'step', 13, 'step_write'),
    (3, 'io', 14, 'io_write'),
    (4, 'burst', 14, 'burst_write'),
    (5, 'coder', 16, 'cfg_data'),
    (6, 'coder2', 14, 'coder2_write'),
)


def control():
    declarations, banks = [], []
    for addr, name, width, data in BANKS:
        nxt = 'frame_next' if name == 'frame' else ''
        decl = f'  wire [{width-1}:0] {name}'
        if nxt:
            declarations.extend(['  /* verilator lint_off UNUSEDSIGNAL */',
                                 f'{decl}, {nxt};', '  /* verilator lint_on UNUSEDSIGNAL */'])
        else:
            declarations.append(decl + ';')
        banks.append(f"""  config_bank #(.WIDTH({width})) {name}_r (.clk(clk), .rst_n(rst_n),
      .we(cfg_we && cfg_addr == 3'd{addr}), .write_bank(cfg_bank), .data({data}),
      .ctx_next(ctx_next), .value({name}), .next({nxt}));""")
    template = (HERE / 'control.v.in').read_text()
    return template.replace('@DECLARATIONS@', '\n'.join(declarations)).replace(
        '@BANKS@', '\n'.join(banks))


if __name__ == '__main__':
    generate('shifter', positions, 'shifter_positions', control(), output_port='pair')
    generate('shifter', reservation, 'reservation', (HERE / 'tile.v.in').read_text(),
             output='tile_shifter.v', template='tile.v.in')

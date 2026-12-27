"""Chip interfaces and production fabric elaboration. Run as architecture.chip."""
import argparse
from pathlib import Path
from string import Template

from . import fabric as grid

ROOT = Path(__file__).resolve().parents[1]
CLOCK = 'clk rst_n=reset_n'
PARAM = 'param_we param_cell param_addr param_data'
STREAMS = (
    'rd_locked rd_start rd_base rd_length rd_active rd_done',
    'wr_start wr_base wr_length wr_active wr_done',
    'wr_count',
    'rd2_start rd2_base rd2_length',
    'rd2_active rd2_done',
    'wr2_start wr2_base wr2_length',
    'wr2_active wr2_done wr2_count page_counts',
    'pk_count pk_end pk_err pk_overflow pk_pop',
)
MEMORY = ('mem_req mem_we mem_addr mem_wdata', 'mem_ready mem_rvalid mem_rdata')
HOST_BUS = tuple(' '.join('host_' + pin[4:] + '=' + pin for pin in group.split())
                 for group in MEMORY)
HOST = (
    CLOCK, 'data=ui_in op=uio_in[4:2] strobe=uio_in[1] read_data',
    'narrow read_nibble', 'pins bb_oe bb_od bb_val', *MEMORY,
    'cfg_we cfg_addr cfg_data cfg_clear cfg_busy', 'mesh_hold run_req ready',
    *STREAMS, 'host_ev seen seen_clear held_full', 'rx_full rx_over rx_hold rx_pop', PARAM,
)
STORE = (
    CLOCK + ' clear=cfg_clear',
    'we=cfg_we addr=cfg_addr data=cfg_data busy=cfg_busy',
    'strobe=cfg_strobe addr_q=cfg_addr_q data_q=cfg_data_q latch_rn=cfg_rn',
    'cfg_top',
)
FABRIC = (
    CLOCK + ' run_req mesh_hold host_ev', 'seen seen_clear', PARAM,
    '// The store still owns strobe_ff. In the switch grid its duplicate',
    '// payload flops have no consumers and synthesis can remove them.',
    'cfg_strobe cfg_addr=mem_addr cfg_data=mem_wdata cfg_rn=fabric_rn',
    'cfg_top pins pad_oe pad_out ready', *HOST_BUS, *STREAMS,
    'host_valid host_byte held_full', 'rx_pop rx_full rx_over rx_hold',
)


def instance(name, groups):
    lines = []
    seen = set()
    for group in groups:
        if group.startswith('//'):
            lines.append(group)
            continue
        ports = []
        for binding in group.split():
            port, _, signal = binding.partition('=')
            if port in seen:
                raise ValueError(f'duplicate {name}.{port}')
            seen.add(port)
            ports.append(f'.{port}({signal or port})')
        lines.append(', '.join(ports) + ',')
    return '  ' + name + '(\n    ' + '\n    '.join(lines)[:-1] + ');'


def project(text):
    for name, groups in [('host_interface host', HOST), ('config_store store', STORE),
                         ('mesh_soc fabric', FABRIC)]:
        start = text.index('  ' + name + '(')
        end = text.index(');', start) + 2
        rendered = instance(name, groups)
        if name == "mesh_soc fabric":
            rendered = rendered.replace("fabric(\n", "fabric(\n`endif\n", 1)
        text = text[:start] + rendered + text[end:]
    return text


def mesh(text):
    # Preserve the historical non-GRID15 slot 6 alias.
    def cells(kind):
        return ', '.join(str(c) for c, k in enumerate(grid.KINDS)
                         if k == kind and c != grid.WORD_PORT)

    start = text.index('    case (c)', text.index('  function integer kind('))
    end = text.index('    endcase', start)
    text = text[:start] + f"""    case (c)
      {cells('timer')}: kind = TIMER;  // 8, 11: revision D (io in edge_io)
      {cells('shifter')}:         kind = SHIFTER;
      {grid.WORD_PORT}:                    kind = SLOT6_KIND;
      default:              kind = LOGIC;     // {cells('logic')}
""" + text[end:]
    start = text.index('  localparam WORD_SLOT = ')
    text = text[:start] + f'  localparam WORD_SLOT = {grid.WORD_PORT}' + text[text.index(';', start):]
    start = text.index('  // Physical switch index')
    end = text.index('`else', start)
    rows = []
    for y in range(grid.ROWS):
        row = range(y*grid.COLS, (y+1)*grid.COLS)
        rows.append('     ' + ' '.join(f'{p:2}: owner={grid.OWNER[p]};'.ljust(13)
                                       for p in row).rstrip())
    template = Template(Path(__file__).with_name('grid15.v.in').read_text())
    body = template.substitute(
        owners='\n'.join(rows), main=grid.MAIN, aux=grid.AUX, tap=grid.NORTH_TAP,
        main_cell=grid.OWNER[grid.MAIN], aux_cell=grid.OWNER[grid.AUX],
        main_mask=f'{grid.injection_mask(grid.MAIN):08x}',
        aux_mask=f'{grid.injection_mask(grid.AUX):08x}',
        tap_mask=f'{grid.injection_mask(grid.NORTH_TAP):08x}',
        base=grid.BASE[0], middle=grid.BASE[5]-grid.BASE[0], bottom=grid.BASE[10]-grid.BASE[0],
        outer_stride=grid.BASE[2]-grid.BASE[1], inner_stride=grid.BASE[7]-grid.BASE[6])
    return text[:start] + body + text[end:]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--compiler', type=Path)
    args = parser.parse_args()
    outputs = {}
    for filename, render in [('project.v', project), ('mesh.v', mesh)]:
        path = ROOT / 'src' / filename
        outputs[path] = render(path.read_text())
    if args.compiler:
        outputs[args.compiler / 'backend/native/grid15_layout.h'] = grid.native()
    for path, expected in outputs.items():
        if not path.exists() or path.read_text() != expected:
            if args.check:
                raise SystemExit(f'stale architecture output {path}')
            path.write_text(expected)


if __name__ == '__main__':
    main()

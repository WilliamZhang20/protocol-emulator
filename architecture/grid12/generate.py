"""Generate the GRID12 controller and its PEak datapath kernels."""
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from architecture.peak_build import generate
from architecture.grid12.config.loader import loader
from architecture.peak_lower import lower
from architecture.grid12.pe.control import phase_control
from architecture.grid12.pe.execute import execute
from architecture.grid12.interconnect.switch import switch
from architecture.grid12.pe.datapath import line_step, timer_step, frame_admission, uart_trailer, host_capture

if __name__ == '__main__':
    generate('grid12', loader, 'grid12_loader', '', output='grid12_loader.v')
    parts = [(HERE/'pe/control.v.in').read_text().rstrip()]
    with tempfile.TemporaryDirectory() as tmp:
        for name, model in [('temporal_execute', execute), ('temporal_line_step', line_step), ('temporal_timer_step', timer_step),
                            ('temporal_frame_admission', frame_admission), ('temporal_uart_trailer', uart_trailer),
                            ('temporal_host_capture', host_capture)]:
            path = Path(tmp) / name
            lower(model, name, path, scalar=True)
            parts.append(path.with_suffix('.v').read_text().strip())
    generate('grid12', phase_control, 'phase_control', '\n\n'.join(parts),
             output='temporal_pe.v', scalar=True, template='pe/control.v.in, pe/execute.py, pe/datapath.py')
    generate('grid12', switch, 'temporal_switch_kernel', (HERE/'interconnect/grid.v.in').read_text(),
             output='temporal_grid.v', template='interconnect/grid.v.in')

    from architecture.grid12.blocks import BLOCKS, module
    from architecture.grid12.interconnect.fabric import TILES
    for output, (template, models) in BLOCKS.items():
        wrapper = (HERE/template).read_text().replace('@ROLES@', TILES)
        parts = [wrapper.rstrip()]
        with tempfile.TemporaryDirectory() as tmp:
            for model in models[:-1]:
                path = Path(tmp) / module(model, output)
                lower(model, module(model, output), path, scalar=True)
                parts.append(path.with_suffix('.v').read_text().strip())
        generate('grid12', models[-1], module(models[-1], output), '\n\n'.join(parts),
                 output=output+'.v', template=template, scalar=True)

"""Generate the GRID12 controller and its PEak datapath kernels."""
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from architecture.peak_build import generate
from architecture.peak_lower import lower
from architecture.temporal.control import phase_control
from architecture.temporal.switch import switch
from architecture.temporal.datapath import line_step, timer_step, frame_admission, uart_trailer, host_capture

if __name__ == '__main__':
    parts = [(HERE/'control.v.in').read_text().rstrip()]
    with tempfile.TemporaryDirectory() as tmp:
        for name, model in [('temporal_line_step', line_step), ('temporal_timer_step', timer_step),
                            ('temporal_frame_admission', frame_admission), ('temporal_uart_trailer', uart_trailer),
                            ('temporal_host_capture', host_capture)]:
            path = Path(tmp) / name
            lower(model, name, path)
            parts.append(path.with_suffix('.v').read_text().strip())
    generate('temporal', phase_control, 'phase_control', '\n\n'.join(parts),
             template='control.v.in, datapath.py')
    generate('temporal', switch, 'temporal_switch_kernel', (HERE/'grid.v.in').read_text(),
             output='temporal_grid.v', template='grid.v.in')

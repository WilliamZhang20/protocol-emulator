"""Generate the CRC register map and the PEak serial step."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from architecture.peak_build import generate
from architecture.crc.datapath import datapath

# Host addresses increase in declaration order, low half first.
REGISTERS = (('poly', 32), ('check', 32), ('absorb_cfg', 11),
             ('emit_cfg', 11), ('shape', 12), ('gate_cfg', 12))


def control():
    declarations, reset, writes = [], [], []
    addresses = {}
    for name, width in REGISTERS:
        addresses[name] = len(writes)
        declarations.append(f'  reg [{width-1}:0] {name};')
        reset.append(f"      {name:<10} <= {width}'d0;")
        for offset in range(0, width, 16):
            bits = min(16, width - offset)
            dst = f'{name}[{offset+bits-1}:{offset}]' if width > 16 else name
            src = 'cfg_data' if bits == 16 else f'cfg_data[{bits-1}:0]'
            # Preserve the original default arm for register 7, including
            # the existing behavior on unknown address bits in simulation.
            label = 'default' if len(writes) == 7 else f"3'd{len(writes)}"
            writes.append(f"        {label}: {dst} <= {src};")
    assert len(writes) == 8
    template = (HERE / 'control.v.in').read_text()
    template = template.replace('@SHAPE_ADDR@', f"3'd{addresses['shape']}")
    return template.replace('@DECLARATIONS@', '\n'.join(declarations)).replace(
        '@RESET@', '\n'.join(reset)).replace('@WRITES@', '\n'.join(writes))


if __name__ == '__main__':
    generate('crc', datapath, 'crc_step', control())

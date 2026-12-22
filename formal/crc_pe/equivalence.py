"""Inductively compare the original CRC and all writes with serial capture disabled."""
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent


def instrument(text, mode):
    # Include the reference's registered width decode in the invariant.
    assert text.count('module crc_pe (') == 1
    text = text.replace('module crc_pe (', 'module crc_pe (output wire [212:0] relation,')
    return text.replace('endmodule', '  assign relation = {' + mode + ', mask, top, '
                        'poly, check, absorb_cfg, emit_cfg, shape[9:0], gate_cfg, carry, '
                        'bit_pos, crc, ok_r, out_r};\nendmodule', 1)


def prove(yosys):
    old = (HERE/'original.v.ref').read_text()
    new = (HERE.parents[1]/'src/crc_pe.v').read_text()
    # Constrain only the extra bit of shape writes. The same bit in the
    # polynomial, check value and all other host writes remains arbitrary.
    write = 'shape <= cfg_data[11:0]'
    assert new.count(write) == 1
    new = new.replace(write, "shape <= {1'b0, cfg_data[10:0]}")
    with tempfile.TemporaryDirectory() as temp:
        (Path(temp)/'gold.v').write_text(instrument(old, "1'b0"))
        (Path(temp)/'gate.v').write_text(instrument(new, 'shape[11]'))
        subprocess.run([yosys, '-s', HERE/'equivalence.ys'], cwd=temp, check=True)


if __name__ == '__main__':
    prove(sys.argv[1])

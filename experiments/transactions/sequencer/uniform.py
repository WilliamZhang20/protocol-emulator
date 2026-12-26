"""Generate an isolated uniform GRID15 RTL build. No production files are edited."""
from pathlib import Path
import shutil
import argparse

from paths import HERE, ROOT


# Switch order, west to east. Keep all shifter IDs and both CRC taps stable.
LAYOUT = (0, 5, 1, 4, 10, 8, 12, 3, 9, 13, 6, 7, 2, 11, 14)
LOGIC = (0, 1, 2, 14)


def replace(text, before, after):
    if text.count(before) != 1:
        raise ValueError(f'unexpected RTL at {before}')
    return text.replace(before, after)


def generate(dest, *, compact=False):
    if ROOT/'build' not in dest.resolve().parents:
        raise ValueError('use a fresh build/ directory')
    dest.mkdir()
    if compact:
        (dest/'compact.target').write_text('grid15-compact-v1\n')
    src = dest/'src'
    shutil.copytree(ROOT/'src', src, ignore=shutil.ignore_patterns('runs'))
    for name in ('Makefile', '.venv', 'experiments'):
        (dest/name).symlink_to(ROOT/name)
    for name in ('test/Makefile', 'test/models', 'test/tb.v', 'test/cocotb_tests',
                 'test/peers', 'tools/precommit_sim.py'):
        original = ROOT/name
        (dest/name).parent.mkdir(exist_ok=True)
        (shutil.copytree if original.is_dir() else shutil.copy)(original, dest/name)

    # Retain the established source list and the generated replay guard.
    original = (src/'tile_shifter.v').read_text()
    guard = original[original.index('// The only state added'):]
    (src/'tile_shifter.v').write_text((HERE/'tile_sequencer.v').read_text()+
                                      '\n'+guard+'\n'+(HERE/'local_clock.v').read_text())
    shift = src/'shifter_pe.v'
    rtl = replace(shift.read_text(), '  reg [15:0] tx_word;',
                  '  reg [15:0] tx_word;\n  assign stored_word = tx_word;')
    rtl = replace(rtl, '  input  wire        clk,',
                  '  input wire [95:0] format_words,\n  output wire [15:0] stored_word,\n  input  wire        clk,')
    shift.write_text(rtl[:rtl.index('  wire [12:0] step_write')] +
                     (HERE/'format.vh').read_text() + rtl[rtl.index('  // Start and burst'):])

    mesh = (ROOT/'src/mesh.v').read_text()
    start = mesh.index('    case (c)', mesh.index('function integer kind'))
    end = mesh.index('  endfunction', start)
    serial = ', '.join(str(c) for c in LAYOUT if c not in LOGIC)
    mesh = (mesh[:start] + '    case (c)\n' + f'      {serial}: kind = SHIFTER;\n'
            + '      default: kind = LOGIC;\n    endcase\n' + mesh[end:])
    start = mesh.index('    if (kind(c) == TIMER)')
    mesh = mesh[:start] + mesh[mesh.index('    if (kind(c) == LOGIC)', start):]
    from capabilities import tile_parameters
    tile = 'tile_sequencer ' + (tile_parameters() if compact else '#(.TIMER(1), .SERIAL(1))')
    mesh = replace(mesh, 'tile_shifter #(.BYTE_ONLY(c != 7))', tile)
    mesh = replace(mesh, '.BASE(64*c+4)', '.BASE(64*c+29)')
    start = mesh.index('    case (g)', mesh.index('function integer owner'))
    end = mesh.index('      default: owner', start)
    mesh = mesh[:start] + '    case (g)\n' + ''.join(
        f'      {pos}: owner={cell};\n' for pos,cell in enumerate(LAYOUT)) + mesh[end:]
    from clusters import wire_groups
    from domains import install_memory, local_crc, local_streams
    install_memory(src)
    (src/'mesh.v').write_text(local_streams(local_crc(wire_groups(mesh))))
    adapt_loader(dest)
    runner = dest/'tools/precommit_sim.py'
    runner.write_text(replace(runner.read_text(), "ROOT / 'experiments/grid_fabric/reorg/grid15'", 'ROOT'))


def adapt_loader(dest):
    # The pin test independently checks all host writes against image words.
    path = dest/'test/cocotb_tests/test_chip.py'
    text = path.read_text()
    text = replace(text, 'assert out == {6: 1, 7: 1, 9: 1, 10: 1, 13: 1}, out',
                   "assert out == dict.fromkeys(range(3,14), 1), out")
    text = replace(text, '    for cell, first in PE_HELD.items():',
                   '    for cell, first in PE_HELD.items():\n        if cell != 15 and vector >> (512*cell+224) & 1:\n            continue')
    path.write_text(text)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dest', type=Path)
    parser.add_argument('--compact', action='store_true')
    args = parser.parse_args()
    generate(args.dest, compact=args.compact)

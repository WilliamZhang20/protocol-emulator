"""Compare all elaborated mesh source indices with the switch translator."""
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'experiments/switch_grid'))
import translate

# Only constant functions are exercised. Ignore unresolved tile instances.
BENCH = """
module check;
  mesh m();
  integer c, n;
  initial
    for (c=0; c<15; c=c+1)
      for (n=0; n<60; n=n+1)
        $display("%0d %0d %0d %0d",c,n,m.sw_bits(c),m.sw_entry(c,n));
endmodule
"""


def check():
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, 'check.v').write_text(BENCH)
        subprocess.run(['iverilog', '-g2012', '-i', '-DLUT_CASCADE', '-s', 'check',
                        '-o', 'sim', 'check.v', ROOT / 'src/mesh.v'], check=True, cwd=tmp)
        lines = subprocess.check_output(['vvp', 'sim'], cwd=tmp, text=True).splitlines()
    if len(lines) != 900:
        raise ValueError(f'Expected 900 source entries, got {len(lines)}')
    for cell in range(15):
        entries = [256 + 16*g + s if kind == 'sw' else 4*(15 + g) + s
                   for kind, g, s in translate.sw_list(cell)]
        for n in range(60):
            expected = (cell, n, translate.sw_bits(cell), entries[n] if n < len(entries) else -1)
            actual = tuple(map(int, lines[cell*60+n].split()))
            if expected != actual:
                raise ValueError(f'Switch entry mismatch, expected {expected}, got {actual}')
    print('All 900 source entries and 15 selector widths match the translator')


if __name__ == '__main__':
    check()

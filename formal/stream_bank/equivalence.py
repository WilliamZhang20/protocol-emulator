"""Compare complete bank transitions, exposing the SRAM pin interface."""
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def expose(path):
    # The array itself is unchanged. Compare all pins it observes on each
    # cycle, feeding arbitrary identical read bytes to both implementations.
    rtl = path.read_text()
    start = rtl.index('  sram_wrapper #')
    end = rtl.index('  reg [CLIENTS-1:0] issued;', start)
    ref = (HERE / 'original.v.ref').read_text()
    assert rtl[start:end] == ref[ref.index('  sram_wrapper #'):ref.index('  reg [CLIENTS-1:0] issued;')]
    rtl = rtl[:start] + '''  assign pins = {sel_we, sel_addr, sel_wdata};
  assign rdata = read_byte;
''' + rtl[end:]
    return rtl.replace('  input  wire        clk,', '''  output wire [18:0] pins,
  input wire [7:0] read_byte,
  input  wire        clk,''', 1)


with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    for tag, path in [('gold', HERE / 'original.v.ref'), ('gate', ROOT / 'src/stream_bank.v')]:
        (work / f'{tag}.v').write_text(expose(path))
    for count in (3, 5):
        script = ''
        for tag in ('gold', 'gate'):
            script += f'''
                read_verilog -sv {tag}.v
                chparam -set CLIENTS {count} stream_bank
                prep -top stream_bank -flatten; opt
                rename stream_bank {tag}; design -stash {tag}
            '''
        script += '''
            design -copy-from gold gold
            design -copy-from gate gate
            equiv_make gold gate equiv; hierarchy -top equiv; opt_clean
            equiv_simple -seq 2; equiv_induct -seq 3; equiv_status -assert
        '''
        subprocess.run([sys.argv[1], '-Q', '-p', script], cwd=tmp, check=True)

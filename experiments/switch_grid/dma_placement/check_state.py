"""Inductive checks on actual RTL state transitions with arbitrary port traffic."""
from pathlib import Path
import os
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / 'src'
YOSYS = os.environ.get('YOSYS', ROOT / '.tools/oss-cad-suite/bin/yosys')


def prove(work, top, source, extra=''):
    path = work / f'{top}.sv'
    path.write_text(source)
    subprocess.run([YOSYS, '-Q', '-p', f"""
        read_verilog -formal -sv {path} {extra}
        prep -top {top} -flatten; chformal -lower
        memory_map; opt; dffunmap; opt_clean
        sat -verify -prove-asserts -tempinduct -set-init-zero -seq 1 -maxsteps 6
    """], cwd=ROOT, check=True)


def check(work):
    for top in ('stream_reader', 'stream_writer'):
        source = (SRC / f'{top}.v').read_text()
        assert 'fifo[tail]' in source and source.index('fifo[tail]') < source.index('endmodule')
        # The old explicit write pointer remains in the generic controller.
        # Prove the new two-slot expression agrees at every clock.
        prove(work, top, source.replace('endmodule', '''
  always @* assert(tail == wr);
endmodule''', 1))

    # Cut at the writer's valid/data and memory grant inputs. Keep the
    # production writer and all packet accounting, including busy starts.
    soc = (SRC / 'mesh_soc.v').read_text()
    writer = soc[soc.index('  // Writer: word network'):soc.index('  wire rd2_req')]
    accounting = soc[soc.index('  // Bytes written so far'):soc.index('endmodule')]
    harness = '''
module packet_check(input clk, rst_n, wr_start, m_wr_valid, pk_pop,
                    input [15:0] m_wr_data, input [10:0] wr_base, wr_length,
                    input [4:0] m_ready);
  wire m_wr_ready, wr_active, wr_done, pk_err;
  wire [10:0] wr_count, pk_end;
  wire [2:0] pk_count;
  reg pk_overflow;
''' + writer + accounting + '''
  reg [10:0] accepted_ref;
  always @(posedge clk)
    if (!rst_n || wr_start) accepted_ref <= 0;
    else if (m_wr_valid && m_wr_ready) accepted_ref <= accepted_ref + 1'b1;

  always @* begin
    assert(wr_queued <= 2);
    assert(pk_initial <= 2);
    assert(packet_end == accepted_ref + 11'd1);
  end
endmodule
'''
    prove(work, 'packet_check', harness, 'src/stream_writer.v')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp))

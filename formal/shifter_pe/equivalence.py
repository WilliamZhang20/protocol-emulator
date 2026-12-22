"""Inductive shifter equivalence for the single-context tile and all host writes."""
import re
import subprocess
import sys
import tempfile
from pathlib import Path
SRC = Path(__file__).resolve().parents[2] / 'src'
REFERENCE = Path(__file__).with_name('original.v.ref')


def change(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f'expected one proof anchor: {old}')
    return source.replace(old, new)


# State correspondence includes all datapath registers. Shadow config banks
# cannot be read in the chip. Compare active configuration in compact form.
STATE = '''
tx_word rx_word post_cap par_cap post_wrong index active_r lead_wait
push_pending push_byte push_eop push_err overrun out_r burst_end_seen
word_eop word_err ahead_valid ahead_byte ahead_err run_len cur_bit armed
skip_left mid stuffing tailing tail_left prev_in stuff_err first_half
manch_err word_bad last_word crc_absorb_r crc_bit_r crc_emit_r last_index
late_valid late_last late_eop late_pos late_byte frame coder
'''.split()


def instrument(source, name, current):
    s = change(source, 'module shifter_pe', 'module '+name)
    s = change(s, 'input  wire [63:0] lines,', 'input wire [5:0] sinks,')
    s = change(s, '  reg [15:0] tx_word;', """  wire [63:0] lines = {29'b0, sinks[5:4], 28'b0, sinks[3:0], 1'b0};
  reg [15:0] tx_word;""")
    s = s.replace('.write_bank(cfg_bank)', ".write_bank(2'b11)").replace('.ctx_next(ctx_next)', ".ctx_next(1'b0)")
    s = change(s, '  output wire        crc_emit', '  output wire [511:0] relation,\n  output wire        crc_emit')
    parts = STATE.copy()
    if name == 'gold':
        # Relate the original active selectors to the stored local codes.
        start = current.index('  function automatic [2:0] pulse_sel')
        end = current.index('  wire [63:0] events')
        s = change(s, 'endmodule', current[start:end]+'endmodule')
        for field in ('step','io','burst','coder2'):
            expr = re.search(field+r'_write = TILE_LINES \? (.*?) : cfg_data', current, re.S)[1]
            parts.append(expr.replace('cfg_data',field))
        parts.extend(['data_last','data_end','par_end','len_mask'])
    else:
        s = change(s, 'parameter TILE_LINES = 0', 'parameter TILE_LINES = 1')
        parts.extend(['step','io','burst','coder2','data_last','parity_index',
                      "parity_index + {4'b0,parity_en}",'len_mask'])
    return s.replace('endmodule', '  assign relation = {'+', '.join(parts)+'};\nendmodule', 1)


def prove(yosys):
    current = (SRC/'shifter_pe.v').read_text()
    prove_sources(yosys, REFERENCE.read_text(), current)


def prove_sources(yosys, reference, current):
    with tempfile.TemporaryDirectory(dir='.') as tmp:
        for name,source in [('gold',reference),('gate',current)]:
            (Path(tmp)/(name+'.v')).write_text(instrument(source,name,current))
        # Establish the state relation after reset. Then prove outputs
        # immediately and relation preservation for arbitrary legal state.
        script = f"""
read_verilog {SRC}/config_bank.v gold.v gate.v
proc; flatten gold gate
opt -full
miter -equiv -make_outcmp -flatten gold gate miter
hierarchy -top miter
opt_clean
sat -seq 2 -set-at 1 in_rst_n 0 -prove-skip 1 -prove cmp_relation 1 -verify
sat -seq 2 -set-at 1 cmp_relation 1 -prove-skip 1 -prove cmp_relation 1 -verify
sat -seq 1 -set-at 1 cmp_relation 1 -prove trigger 0 -verify
"""
        subprocess.run([yosys,'-p',script],cwd=tmp,check=True)


if __name__ == '__main__':
    prove(sys.argv[1])

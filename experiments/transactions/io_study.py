"""Count post-placement pad source needs and price row-restricted muxes."""
from collections import Counter
from itertools import permutations
from pathlib import Path
import subprocess
import sys
import tempfile

from area import ROOT, SRC, measure
sys.path.insert(0, str(ROOT))
from architecture.fabric import OWNER, POSITION

# Each bit enables one row for both the data and output-enable selector.
BANKS = {
    'global': (7, 7, 7, 7, 7, 7),
    'local': (1, 1, 2, 2, 4, 4),
    'pairs': (3, 3, 5, 5, 6, 6),
    'mixed': (1, 2, 4, 7, 7, 7),
    'hybrid': (1, 2, 4, 3, 6, 7),
    'two_global': (1, 2, 4, 4, 7, 7),
    'one_global': (1, 2, 4, 4, 3, 7),
}


def channels(path):
    image = sum(int(w, 16) << (32*i) for i, w in enumerate(path.read_text().split()))
    result = []
    for u in range(3):
        config = image >> (8*996 + 80*u)
        for k in range(2):
            if (config >> (40+6*k)) & 1:
                rows = 0
                for shift in (52, 58):
                    source = ((config >> (shift+12*k)) & 63) - 2
                    if source >= 0:
                        rows |= 1 << (POSITION[source//4]//5)
                result.append(rows)
    return tuple(result)


def fits(needs, banks):
    # Assign whole drivers to distinct channels without moving any PEs.
    return any(all(n & b == n for n, b in zip(needs, order))
               for order in permutations(banks, len(needs)))


def source(banks, style='rows'):
    mesh = (SRC/'mesh.v').read_text()
    block = Path(__file__).with_name('pad_rows.v.in').read_text()
    owners = ''.join(f'{i}: owner={v};\n' for i, v in enumerate(OWNER))
    mask = sum(m << (3*i) for i, m in enumerate(banks))
    block = block.replace('assign selected[pc] =', 'assign selected[pc] = allowed[3*(ps/2)+pr] &&')
    if style == 'flat':
        block = block[:block.index('    wire [5:0] addr')] + """
    wire [63:0] inputs = {2'b00, taps, 2'b10};
    assign pad_sources[ps] = inputs[sel];
  end endgenerate
"""
    if style == 'banked':
        begin = mesh.index('  wire [4*EDGE-1:0] pad_sources;')
        block = mesh[begin:mesh.index('`endif', begin)]
    return f"""module pad_mux(input [239:0] edge_cfg_q, input [59:0] taps, output [11:0] result);
localparam EDGE=3;
localparam [17:0] allowed=18'd{mask};
function integer owner(input integer i);
case(i)
{owners} default:owner=-1;
endcase
endfunction
wire [3:0] local_tap[0:14];
genvar k;
generate for(k=0;k<15;k=k+1) assign local_tap[k]=taps[4*k+:4]; endgenerate
{block}
assign result=pad_sources;
endmodule
"""


def price(banks, style='rows'):
    with tempfile.NamedTemporaryFile(mode='w', suffix='.v') as f:
        f.write(source(banks, style))
        f.flush()
        measure('pad_mux', f'fabric_tap.v {f.name}')


def prove(style):
    with tempfile.NamedTemporaryFile(mode='w', suffix='.v') as f:
        f.write(source(BANKS['global']).replace('module pad_mux', 'module reference'))
        f.write(source(BANKS['global'], style))
        f.flush()
        script = f"""
            read_verilog -sv -nosynthesis fabric_tap.v {f.name}
            proc; flatten reference pad_mux; opt_clean
            miter -equiv -flatten reference pad_mux check
            hierarchy -top check
            opt; sat -verify -prove trigger 0 check
        """
        subprocess.run([ROOT / '.tools/oss-cad-suite/bin/yosys', '-qp', script],
                       cwd=SRC, check=True)
        print(style, 'equivalent', flush=True)


if __name__ == '__main__':
    files = sorted(Path(sys.argv[2]).glob('*.hex'))
    assert files
    patterns = Counter(channels(f) for f in files)
    print('images by number of outputs:', sorted(Counter(len(channels(f)) for f in files).items()))
    for name, banks in BANKS.items():
        failed = sum(n for needs, n in patterns.items() if not fits(needs, banks))
        print(name, 'unassigned', failed, 'of', len(files), flush=True)
        price(banks)
    for style in ('flat', 'banked'):
        prove(style)
        price(BANKS['global'], style)
    measure('edge_io', '-DGRID15 io_pe.v edge_io.v', 'UNITS 3')

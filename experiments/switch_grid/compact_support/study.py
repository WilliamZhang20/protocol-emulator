"""Build Yosys studies for isolated area and cycle equivalence in OUT."""
from pathlib import Path
import re
import sys
import subprocess

SRC = Path(__file__).resolve().parents[3] / 'src'


def rtl(module, optimized):
    if optimized:
        return (SRC / (module + '.v')).read_text()
    return subprocess.check_output(
        ['git', 'show', f'e6e9f42:src/{module}.v'], cwd=SRC, text=True)


store = (SRC/'config_store.v').read_text()
io = (SRC/'io_pe.v').read_text()
latch = (SRC/'config_latch.v').read_text()


def ports(v):
    for line in v.splitlines():
        m = re.match(r'  (input|output)\s+(wire|reg)\s*(\[\d+:0\])?\s*(.*)',line)
        if m:
            for name in m[4].split('//')[0].strip().rstrip(',').split(','):
                yield m[1], m[3] or '', name.strip()


def wrapper(text, shared, suffix, proof):
    # Expose the non-port state to strengthen one-step induction.
    state = 's1,s2,s_prev,pend,p_op,p_data,mem_wait,hi,view_hi,addr,run,hold,rd_done_s,wr_done_s,rd2_done_s,wr2_done_s,pin_s1,pin_s2'
    if proof:
        text = text.replace('module host_interface (','module host_interface (output wire [59:0] state,')
        text = text.replace('endmodule', 'assign state = {1\'b0,'+state+'};\nendmodule')
    text = text.replace('module host_interface ', 'module host_interface'+suffix+' ')
    decl, con, obs = [], [], []
    for direction, size, name in ports(text):
        if name == 'cfg_busy':
            continue
        if direction == 'input':
            decl.append(f'input wire {size} {name}')
        else:
            obs.append(f'wire {size} {name};')
        con.append(f'.{name}({name})')
    out = [n for direction,_,n in ports(text) if direction=='output'
           and n not in ('mem_addr','mem_wdata')]
    if proof:
        out += ['state','phase']
        obs.append('wire [59:0] state; wire [2:0] phase;')
        con.append('.state(state)')
    out += ['mem_req ? mem_addr : 11\'d0','mem_req ? mem_wdata : 8\'d0',
            'cfg_busy','pulse','rn']
    address, byte = ('mem_addr','mem_wdata') if shared else ('aq','dq')
    if proof:
        out += [f'cfg_busy ? {address} : 11\'d0',f'cfg_busy ? {byte} : 8\'d0']
    else:
        out += [address,byte]
    phase = ',.phase(phase)' if proof else ''
    body = f"""
module pair{suffix}({','.join(decl)},output wire [511:0] observable);
{' '.join(obs)}
wire [10:0] aq;
wire [7:0] dq;
wire cfg_busy,pulse,rn;
host_interface{suffix} h({','.join(con)},.cfg_busy(cfg_busy));
config_store st(.clk(clk),.rst_n(rst_n),.clear(cfg_clear),.we(cfg_we),
.addr(cfg_addr),.data(cfg_data),.busy(cfg_busy),.strobe(pulse),
.addr_q(aq),.data_q(dq),.latch_rn(rn){phase});
assign observable = {{{','.join(out)}}};
endmodule
"""
    return text+body


def job(name, rtl, script):
    (outdir/(name+'.v')).write_text(rtl)
    (outdir/(name+'.ys')).write_text(script.replace('@',name)+'\n')


def measure(name, rtl, top, params=''):
    job(name,rtl,f"""read_liberty -lib -ignore_miss_func {lib}
read_verilog -sv -DSYNTHESIS @.v
{params}
synth -flatten -top {top} -noabc
dfflibmap -liberty {lib}
abc -liberty {lib}
stat -liberty {lib}""")


def build():
    original = rtl('host_interface', False)
    current = rtl('host_interface', True)
    measure('host00', store+wrapper(original,False,'',False),'pair')
    measure('host11', store+wrapper(current,True,'',False),'pair')
    # Store phase is part of the induction relation, even between strobes.
    ref = store.replace('module config_store (','module config_store (output wire [2:0] phase,')
    ref = ref.replace('endmodule','assign phase = {staged,settle,clear_q};\nendmodule')
    src = ref+wrapper(original,False,'A',True)+wrapper(current,True,'B',True)
    job('proof_host',src,"""read_verilog -sv -nosynthesis @.v
proc
miter -equiv -flatten pairA pairB check
prep -top check -flatten
memory_map
opt
sat -verify -seq 2 -set-at 1 in_rst_n 0 -prove-skip 1 -prove trigger 0
sat -verify -seq 2 -set-at 1 trigger 0 -prove-skip 1 -prove trigger 0""")
    for bits in (0,4):
        measure('cfg%d'%bits, latch+rtl('config_block',bits), 'config_block',
                'chparam -set BASE 996 -set BYTES 30 -set MASK 240\'h'+('0'+'f'*19)*3+' config_block')
    # Observe all enables across the full switch-grid block address range.
    # The latch data and reset connections are unchanged.
    job('proof_cfg', 'module config_latch(input d,en,rn,output q); assign q=en; endmodule\n'
        +rtl('config_block',False).replace('module config_block ', 'module cfg_gold ')
        +rtl('config_block',True).replace('module config_block ', 'module cfg_new '),
        '''read_verilog -sv @.v
chparam -set BASE 960 -set BYTES 146 cfg_gold cfg_new
proc
miter -equiv -flatten cfg_gold cfg_new check
prep -top check -flatten
sat -verify -prove trigger 0''')
    gold = rtl('edge_io', False)
    new = rtl('edge_io', True)
    for name, v in [('edge00',gold), ('edge41',new)]:
        measure(name,io+v,'edge_io','chparam -set UNITS 3 edge_io')
    job('proof_edge41',io+gold.replace('module edge_io ', 'module a ')+new.replace('module edge_io ', 'module b '),
        '''read_verilog -sv @.v
chparam -set UNITS 3 a b
proc
flatten a b
opt_clean
equiv_make a b check
hierarchy -top check
equiv_simple
equiv_status -assert''')


if __name__ == '__main__':
    outdir,lib = Path(sys.argv[1]),sys.argv[2]
    outdir.mkdir(exist_ok=True)
    build()

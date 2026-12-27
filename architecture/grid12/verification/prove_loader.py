"""Prove a complete, gapless image is necessary to release the real GRID12 host."""
import argparse
from pathlib import Path
import subprocess
import tempfile

import z3 as z
from peak import family

from architecture.grid12.config.loader import loader
from architecture.grid12.verification.formal_array import Relation
from architecture.grid12.verification.prove import lowered
from architecture.grid12.verification.prove_state import prove


def host(yosys):
    with tempfile.TemporaryDirectory() as wd:
        out = Path(wd)/'host.smt2'
        subprocess.run([yosys, '-q', '-p',
            'read_verilog -sv -DGRID12 src/grid12_loader.v src/host_interface.v; '
            'prep -flatten -top host_interface; dffunmap; '
            f'write_smt2 -wires "{out}"'], check=True)
        rel = Relation(out.read_text(), 'rst_n addr cfg_we cfg_busy cfg_clear hold go c_op '
                       'mesh_hold run_req load_state mem_addr mem_wdata cfg_data'.split(),
                       'host_interface')
    s = z.Solver()
    s.add(rel.step(0))
    def now(name):
        return rel.wire(0,name)
    def after(name):
        return rel.wire(1,name)
    state, result = now('load_state'), after('load_state')
    addr, write, held = now('addr'), now('cfg_we'), now('hold')
    reset, clear = z.Not(now('rst_n')), now('cfg_clear')
    prove(s,reset,z.And(result==0,z.Not(write),after('mesh_hold')), 'reset')
    prove(s,z.And(z.Not(reset),clear),z.And(result==1,after('hold')), 'arm')
    prove(s,state!=3,z.And(now('mesh_hold'),z.Not(now('run_req'))),'invalid is quiescent')
    prove(s,write,z.And(held,z.Not(now('cfg_busy')),after('hold'),
                       after('mem_addr')==z.Extract(10,0,addr),
                       after('mem_wdata')==now('cfg_data'),after('addr')==addr+1),
          'only accepted data advances the staged payload')
    prove(s,z.And(now('cfg_busy'),now('rst_n')),z.And(z.Not(write),after('mem_addr')==now('mem_addr'),
                                 after('mem_wdata')==now('mem_wdata')), 'busy freezes payload')
    prove(s,z.And(state==2,held,z.UGE(addr,0x1001),z.ULE(addr,0x137f),
                  now('go'),now('c_op')==2,now('rst_n')),write,'accept next byte')
    # Invariant: in SHIFT the staged prefix starts at 0x1000 and addr
    # points just past it. No other entry into SHIFT or SEALED exists.
    prove(s,z.And(state!=2,result==2),z.And(state==1,addr==0x1000,write),
          'unique first byte')
    prove(s,z.And(state!=3,result==3),z.And(state==2,addr==0x137f,write),
          'unique last byte')
    prove(s,z.And(write,state!=2),z.And(state==1,addr==0x1000,result==2),'first write')
    prove(s,z.And(state==2,result==2,z.Not(write)),
          z.And(after('addr')==addr,after('hold')==held),'no seek while streaming')
    prove(s,z.And(state==2,write),result==z.If(addr==0x137f,z.BitVecVal(3,2),z.BitVecVal(2,2)),'advance or seal')
    prove(s,z.And(state==2,now('go'),now('c_op')!=6,z.Not(write)),result!=2,
          'interrupt invalidates prefix')
    prove(s,z.And(state==3,held,now('go'),now('c_op')==2,z.Extract(15,12,addr)==1),
          z.And(z.Not(write),result==0),'reject extra byte')
    print('PASS production host reset, staging, contiguous prefix, seal and abort')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--yosys',default='yosys')
    args = parser.parse_args()
    lowered(family.SMTFamily(),loader,'grid12_loader',args.yosys,'src/grid12_loader.v')
    f = family.PyFamily()
    step = loader(f)()
    state = 0
    def cycle(address, command, go, clear=False):
        return int(step(f.BitVector[2](state), f.BitVector[16](address),
                        f.BitVector[3](command), f.Bit(go), f.Bit(1),
                        f.Bit(clear), f.Bit(1)))
    state = cycle(0x2000, 2, True, True)
    assert state == 1
    for address in range(0x1000, 0x1380):
        assert cycle(address, 2, False) == state
        assert cycle(address, 6, True) == state
        result = cycle(address, 2, True)
        assert result == (7 if address == 0x137f else 6)
        state = result & 3
    host(args.yosys)

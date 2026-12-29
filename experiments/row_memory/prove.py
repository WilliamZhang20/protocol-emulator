"""Prove local progress under explicit producer and consumer contracts."""
import argparse
from itertools import product
from pathlib import Path
import subprocess
import tempfile

from peak import family
from pysmt.shortcuts import Solver
import z3 as z

from architecture.verification.formal.array_model import Relation
from architecture.verification.formal.prove_state import prove
from experiments.row_memory.model import descriptor, credit, request, tap, schedule, lane, buffer
from experiments.row_memory.edge_crc import edge_crc


def arbiter(yosys, clients):
    with tempfile.TemporaryDirectory() as work:
        path = Path(work)/'bank.smt2'
        subprocess.run([yosys, '-q', '-p',
                        'read_verilog -sv -lib src/sram_wrapper.v; read_verilog -sv src/stream_bank.v; '
                        f'chparam -set CLIENTS {clients} stream_bank; hierarchy -top stream_bank; '
                        'proc; flatten; delete t:*sram_wrapper*; opt_clean; dffunmap; '
                        f'write_smt2 -wires "{path}"'],check=True)
        bank = Relation(path.read_text(),'rst_n enable req ready we rvalid'.split(),'stream_bank')
    w = bank.wire
    s = z.Solver()
    for t in range(clients):
        s.add(bank.step(t),w(t,'rst_n'),w(t,'enable'))
    g = w(0,'ready')
    prove(s,True,z.And(g & (g-1)==0,g & ~w(0,'req')==0,(g==0)==(w(0,'req')==0),
                       w(2,'rvalid')==(g & ~w(0,'we'))),'unique grant and exact read latency')
    for i in range(clients):
        def hits(t,k):
            return (w(t,k) & (1<<i))!=0
        prove(s,z.And(*(hits(t,'req') for t in range(clients))),
              z.Or(*(hits(t,'ready') for t in range(clients))),f'bounded service of client {i}')
    print(f'PASS {clients}-client production bank, persistent requests served within {clients} cycles')


def kernels():
    f = family.SMTFamily()
    s = z.Solver()

    symbols = {}
    def result(model):
        step = model(f)
        for name,kind in step.input_t.field_dict.items():
            if name not in symbols:
                symbols[name] = kind(name=name)
        args = [symbols[name] for name in step.input_t.field_dict]
        with Solver(name='z3') as bridge:
            return bridge.converter.convert(step()(*args).value)

    rst, start, chain, previous, enabled, retire = z.Bools('rst_n start chain previous enabled retire')
    left, length = z.BitVecs('left length',11)
    base, cursor = z.BitVecs('base cursor',10)
    state = result(descriptor)
    prove(s,z.Not(rst),state==0,'reset')
    prove(s,z.And(rst,left==0,enabled,z.If(chain,previous,start)),
          state==z.Concat(z.BitVecVal(0,1),length,base),'local launch')
    prove(s,z.And(rst,left!=0,z.Not(retire)),state==z.Concat(z.BitVecVal(0,1),left,cursor),
          'blocked descriptors cannot advance')
    prove(s,z.And(rst,left!=0,retire),
          z.And(z.Extract(9,0,state)==cursor+1,z.Extract(20,10,state)==left-1,
                (z.Extract(21,21,state)==1)==(left==1)),'strict rank and exact completion')
    phase, limit, slot = z.BitVecs('phase limit slot',2)
    step = result(schedule)
    active = result(tap)
    site = z.BitVec('site',4)
    valid, pending, busy, reader, move, grant, response = z.Bools('valid pending busy reader move grant response')
    eligible = z.And(busy,z.If(reader,valid,z.Not(pending)))
    prove(s,z.ULT(site,12),active==z.If(z.And(phase==slot,eligible),
          z.BitVecVal(1,12)<<z.ZeroExt(8,site),0),'unique selectable tap')
    visits = []
    current = phase
    for _ in range(4):
        visits.append(current==slot)
        current = z.substitute(step,(phase,current))
    prove(s,z.And(rst,z.ULE(phase,limit),z.ULE(slot,limit)),z.Or(*visits),'bounded slot recurrence')
    c = z.Concat(result(credit), result(request))
    prove(s,z.And(rst,reader,valid,z.Not(move),z.Not(pending),z.Not(grant)),
          c==4,'reader holds a stalled byte')
    prove(s,z.And(rst,z.Not(reader),pending,z.Not(grant)),c==3,'blocked write remains requested')
    prove(s,z.And(rst,reader,pending,response),c==4,'response becomes valid without reissue')
    prove(s,z.And(rst,reader,busy,z.Not(valid),z.Not(pending),grant,z.Not(response)),
          c==3,'grant consumes sole read credit')
    prove(s,z.And(rst,z.Bool('occupied'),z.Not(z.Bool('ready'))),result(buffer)==2,
          'skid occupancy and write protection')
    data = result(lane)
    enables = z.BitVec('enables',6)
    sources = z.BitVec('sources',48)
    for r in range(2):
        for w in range(2,6):
            prove(s,z.And(z.Bool('dual'),enables==((1<<r)|(1<<w))),
                  data==z.Concat(z.Extract(8*w+7,8*w,sources),z.Extract(8*r+7,8*r,sources)),
                  'duplex isolation')
    for k in range(6):
        byte = z.Extract(8*k+7,8*k,sources)
        prove(s,z.And(z.Not(z.Bool('dual')),enables==1<<k),data==z.Concat(byte,byte),'shared byte')
    print('PASS PEak descriptor rank, slot recurrence, credit safety and lane isolation')


def crc_step():
    """Prove every route, word and polynomial against the serial recurrence."""
    f = family.SMTFamily()
    kernel = edge_crc(f)
    args = [kind(name=name) for name,kind in kernel.input_t.field_dict.items()]
    with Solver(name='z3') as bridge:
        nxt = bridge.converter.convert(kernel()(*args).value)
    solver = z.Solver()
    clear = z.Bool('clear')
    cur = z.BitVec('current',45)
    poly, seed = z.BitVecs('polynomial seed',32)
    route, moves, data = z.BitVec('route',2), z.BitVec('moves',3), z.BitVec('data',24)
    crc, queue, left = z.Extract(31,0,cur), z.Extract(39,32,cur), z.Extract(43,40,cur)
    def flag(x,i):
        return z.Extract(i,i,x)==1
    feedback = z.Xor(flag(crc,31),flag(queue,0))
    updated = z.If(left==0,crc,(crc<<1)^z.If(feedback,poly,0))
    prove(solver,clear,nxt==z.ZeroExt(13,seed),'clear dominates traffic')
    for port in range(4):
        offered = flag(moves,port-1) if port else z.BoolVal(False)
        accept = z.And(offered,z.ULE(left,1))
        incoming = z.Extract(8*port-1,8*port-8,data) if port else queue
        expected = z.Concat(
            z.If(z.Or(flag(cur,44),z.And(offered,z.Not(accept))),
                 z.BitVecVal(1,1),z.BitVecVal(0,1)),
            z.If(accept,8,z.If(left==0,left,left-1)),
            z.If(accept,incoming,z.LShR(queue,1)),updated)
        prove(solver,z.And(z.Not(clear),route==port),nxt==expected,
              f'local CRC route {port}, last-bit overlap and sticky overrun')
    print('PASS symbolic CRC step and descriptor isolation')


def concrete():
    f = family.PyFamily()
    req, update = request(f)(), credit(f)()
    for bits in product((0, 1), repeat=8):
        run, read, busy, valid, pending, grant, response, move = bits
        expected = busy and not (pending or valid) if read else pending
        assert int(req(*map(f.Bit, (read, busy, valid, pending)))) == expected
        if read:
            flight = not response and (pending or grant)
            full = response or (valid and not move)
        else:
            flight, full = not grant and (pending or move), False
        state = update(*map(f.Bit, (run, read, valid, pending, grant, response, move)))
        assert int(state) == (flight + 2 * full if run else 0)
    print('PASS PEak Python request and credit sweep')
    tick = schedule(f)()
    select = tap(f)()
    phase = f.BitVector[2]
    for limit in range(4):
        t = phase(0)
        for slot in range(limit+1):
            for p in range(12):
                mask = select(t,phase(slot),f.BitVector[4](p),*map(f.Bit,[1,1,1,0]))
                assert int(mask)==1<<p
            t = tick(f.Bit(1),t,phase(limit))
        assert int(t)==0
    print('PASS PEak Python route sweep')


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--yosys',default='yosys')
    args = p.parse_args()
    concrete()
    crc_step()
    kernels()
    for n in (3,4):
        arbiter(args.yosys,n)

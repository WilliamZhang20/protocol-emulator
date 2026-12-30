"""Production GRID12 SRAM service, FIFO order and segmented descriptor proofs."""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile

import z3 as z

from architecture.verification.formal.array_model import Relation
from architecture.verification.formal.prove_state import prove


def relation(yosys):
    with tempfile.TemporaryDirectory() as wd:
        path = Path(wd)/'memory.smt2'
        subprocess.run([yosys,'-q','-p',
            'read_verilog -sv -lib src/sram_wrapper.v; '
            'read_verilog -sv src/temporal_memory.v src/stream_reader.v src/stream_writer.v src/stream_bank.v; '
            'hierarchy -check -top temporal_memory; proc; flatten; delete t:*sram_wrapper*; '
            'setattr -set keep 1 w:*writer.wdata w:*writer.addr w:*reader.addr w:*reader.rdata; '
            'setundef -undriven -anyseq; memory_map; opt -full; dffunmap; '
            f'write_smt2 -wires "{path}"'],check=True)
        text = path.read_text()
    names = re.findall(r'^; yosys-smt2-wire (\S+) \d+$',text,re.M)
    names += ['host_req','host_we','host_addr','host_ready','host_rvalid','rst_n']
    return Relation(text,names,'temporal_memory')


def bit(v,k):
    return z.Extract(k,k,v)==1


def count(flag):
    return z.If(flag,z.BitVecVal(1,2),z.BitVecVal(0,2))


def host_service(m):
    """A persistent request to one bank survives arbitrary DMA contention."""
    s = z.Solver()
    for t in range(3):
        s.add(m.step(t), m.wire(t, 'rst_n'))
    def w(t, name):
        return m.wire(t, 'host_' + name)

    for bank in (0, 1):
        held = z.And(*(z.And(w(t, 'req'), bit(w(t, 'addr'), 10) == bool(bank))
                       for t in range(3)))
        prove(s, held, z.Or(*(w(t, 'ready') for t in range(3))),
              f'bank {bank} shared host/refill service within three clocks')
    prove(s, True, w(2, 'rvalid') == z.And(w(0, 'ready'), z.Not(w(0, 'we'))),
          'read response exactly two edges after admission')
    print('PASS bank service in three clocks and exact two-edge read response')


def fifo(m,b,read):
    engine = 'reader' if read else 'writer'
    def w(k,t=0):
        return m.wire(t,f'island[{b}].{engine}.{k}')

    def valid(t):
        n = z.ZeroExt(1,w('count',t))
        if not read:
            return z.ULE(n,2)
        n += z.ZeroExt(1,w('inflight',t))
        issued = bit(m.wire(t,f'island[{b}].bank.issued'),1)
        return z.And(z.ULE(n,2),w('inflight',t)==count(issued)+count(w('rvalid',t)))

    s = z.Solver()
    s.add(m.step(0))
    prove(s,z.Not(w('rst_n')),valid(1),'empty on reset')
    s.add(w('rst_n'),valid(0))
    prove(s,True,valid(1),'occupancy and read pipeline induction')
    n = w('count')
    def dequeue(t):
        if read:
            return z.And(w('valid', t), w('consume', t))
        return z.And(w('req', t), w('ready', t))

    push = w('rvalid') if read else z.And(w('valid'), w('accept_ready'))
    pop = dequeue(0)
    data = 'data' if read else 'wdata'
    incoming = w('rdata' if read else 'data')
    def second(t):
        return z.If(w('rd',t),w('fifo[0]',t),w('fifo[1]',t))
    # Ghost FIFO with symbolic payloads. The two physical entries can rotate.
    s.add(w('active'))
    prove(s,True,z.And(w('count',1)==n+count(push)-count(pop),
                       z.Implies(pop,n!=0),z.Implies(z.And(push,z.Not(pop)),n!=2)),
          'conservation and capacity')
    prove(s,z.And(n!=0,z.Not(pop)),w(data,1)==w(data),'blocked head stable')
    prove(s,z.And(n==2,pop),w(data,1)==second(0),'oldest byte first')
    prove(s,z.And(push,n==count(pop)),w(data,1)==incoming,'empty queue bypass order')
    prove(s,z.And(push,n==1+count(pop)),second(1)==incoming,'tail enqueue order')
    issue = z.And(w('req'),w('ready'))
    prove(s,True,w('addr',1)==z.If(issue,w('addr')+1,w('addr')),'sequential address')
    prove(s,z.And(w('req'),z.Not(w('ready'))),w('req',1),'stable request')
    for t in range(1,6):
        s.add(m.step(t),w('rst_n',t))
    if read:
        # The in-flight invariant accounts for both registered macro stages.
        live = z.Or(w('remaining')!=0,w('inflight')!=0)
        prove(s,z.And(n==0,live),z.Or(*(w('valid',i) for i in range(6))),
              'active nonempty descriptor supplies first byte within six observations')
    else:
        prove(s,n!=0,z.Or(*(dequeue(i) for i in range(3))),'writer drains in three')
        prove(s,w('remaining')!=0,z.Or(*(w('accept_ready',i) for i in range(4))),
              'writer capacity returns')
    print('PASS production',b,engine,'inductive capacity, FIFO order and service',flush=True)


def segments(m,side):
    def w(k,t=0):
        return m.wire(t,side+'.'+k)
    s = z.Solver()
    s.add(m.step(0),w('rst_n'))
    for i in range(2):
        occupied = bit(w('occupied'),i)
        choose = bit(w('selected'),i)
        launch = bit(w('launch'),i)
        link = z.Extract(2*i+1,2*i,w('connect'))
        pending = [w(f'island[{i}].{k}') for k in ('a','z')]
        prove(s,True,z.And(link!=3,(link==0)==z.Not(occupied),
                            launch==z.And(z.Not(occupied),z.Or(*pending))),'exclusive work conservation')
        prove(s,z.And(launch,*pending),z.And(choose==bit(w('prefer'),i),
              bit(w('prefer',1),i)!=choose,bit(w('owner',1),i)==choose),'alternate on contention')
        k = f'remaining[{i}]'
        cursor = f'cursor[{i}]'
        active = bit(w('active'),i)
        left = w(k)
        chunk = w(f'chunk[{i}]')
        legal = z.And(active,left!=0,z.ULE(z.ZeroExt(1,left)+z.ZeroExt(1,w(cursor)),2048))
        retire = w(f'stream[{i}].retired')
        prove(s,legal,z.And(chunk!=0,z.ULE(chunk,left),
              z.ULE(z.ZeroExt(2,z.Extract(9,0,w(cursor)))+z.ZeroExt(1,chunk),1024)),
              'positive bank-local chunk')
        prove(s,z.And(legal,retire,chunk!=left),
              z.And(w(cursor,1)==1024,w(k,1)==left-chunk,z.ULT(w(k,1),left),
                    z.ULE(w(k,1),1024),bit(w('active',1),i)),'strictly smaller final segment')
        prove(s,z.And(legal,retire,chunk==left),
              z.And(bit(w('done',1),i),z.Not(bit(w('active',1),i))),'final completion')
    print('PASS',side,'segment progress and exclusive ownership')


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--yosys',default='yosys')
    m = relation(p.parse_args().yosys)
    host_service(m)
    for b in range(2):
        for read in (False,True):
            fifo(m,b,read)
    for side in ('reads','writes'):
        segments(m,side)

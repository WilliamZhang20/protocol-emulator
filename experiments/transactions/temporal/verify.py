"""Check cycle contracts at the external PE ports in RTL and mapped cells."""
import argparse
from pathlib import Path
import random
import subprocess

from examples import EXAMPLES
from wire_cases import bursts, stress
from program import assemble, Step

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
TOOLS=ROOT/'.tools/oss-cad-suite/bin'
OUT=ROOT/'build/temporal/checks'


def inputs(rst=1,run=1,strobe=0,addr=0,data=0,param=None,ev=0,clear=0,
           din=0,sample=0,valid=0,tx=0,ready=1):
    x=0
    for v,n in zip((rst,run,strobe,addr,data,param is not None,param or 0,ev,clear,
                    din,sample,valid,tx,ready),(1,1,1,6,8,1,16,6,1,1,1,1,16,1)):
        assert 0<=v<1<<n
        x=(x<<n)|v
    return x


def configure(role,depth,example):
    _,signals,constants,ops=example
    words=assemble(role,depth,signals,ops)
    values={3*i+j:(w>>(8*j))&255 for i,w in enumerate(words) for j in range(3)}
    values.update({48+2*i+j:(w>>(8*j))&255 for i,w in enumerate(constants) for j in range(2)})
    return [inputs(0,0),inputs(run=0)]+[
        inputs(run=0,strobe=s,addr=a,data=v) for a,v in values.items() for s in (0,1,0)]


def cases():
    yield 'uart_wire',[inputs(ev=i==0,valid=i==0,tx=0x52c0) for i in range(640)]
    yield 'lead',[inputs(ev=1 if i==0 else 2,valid=i==0,tx=0x8000) for i in range(11)]
    yield 'uart_rx',[inputs(ev=(i==0)) for i in range(165)]
    yield 'usb_turn',[inputs(ev={0:1,198:2,203:4,240:1}.get(i,0)) for i in range(475)]
    yield 'usb_eop',[inputs(ev=1,din=x) for x in (1,1,0,1,1,1,1)]
    yield 'i2c_ack',[inputs(ev={0:1,200:6,215:1,216:1}.get(i,2)) for i in range(419)]
    yield 'count',[inputs(ev=1,param={0:2,4:1}.get(i),clear=i==6) for i in range(8)]
    yield 'i3c_phase',[inputs(ev=i in (0,1,2,3,8)) for i in range(13)]
    yield 'rx',[inputs(ev=i==0,din=(0xa6>>(7-(i-1)//4))&1 if 1<=i<=32 else 0,
                      ready=i>=36) for i in range(38)]
    # Two full-duplex words. Samples precede shifts, last shift accepts the next TX.
    yield 'spi',[inputs(ev=int(i in (0,16)) | 2*int(0<i<=32 and i%2==0) | 4*int(i==16),
                        valid=i in (0,16),tx=0xa500 if i==0 else 0x5a00,
                        sample=i<=32 and i%2,din=(0x3cc3>>(15-(i-1)//2))&1 if 1<=i<=32 else 0)
                 for i in range(48)]
    yield 'i3c_tx',[inputs(ev={0:1,32:6,36:16,40:1,72:10,76:16}.get(i,2*int(
                     (0<i<=32 or 40<i<=72) and i%4==0)),valid=i in (0,40),
                     tx=0xb200,param=8 if i==35 else None) for i in range(78)]


def check(name,rows):
    # (ready before edge, PC, pulse, active, level, near, serial, RX, valid, fault)
    pulses=[(i,r[2]) for i,r in enumerate(rows) if r[2]]
    expected={'uart_wire':[(638,1)],'lead':[(9,1)],'uart_rx':[(31,1),(95,2),(159,2)],
              'usb_turn':[(198,1),(203,2),(237,4),(438,1),(472,4)],
              'usb_eop':[(5,1)],'i2c_ack':[(200,1),(213,2),(215,4),(416,1)],
              'count':[(2,1),(5,1),(7,1)],'i3c_phase':[(6,1),(11,1)],
              'rx':[(32,1)],'spi':[(16,1),(32,1),(41,2),(46,4)],
              'i3c_tx':[(32,1),(36,2),(72,4),(76,8)]}
    assert pulses==expected[name],(name,pulses)
    assert not any(r[9] for r in rows),name
    if name=='uart_wire':
        assert [r[6] for r in rows[:638]]==[0]*62+[int(c) for c in '101001011' for _ in range(64)]
    if name=='lead':
        assert [r[6] for r in rows[:9]]==[1,1]+[0]*7
    if name=='usb_eop':
        assert [r[5] for r in rows]==[0,1,0,0,1,1,1]
    if name=='rx':
        assert all(r[7:9]==[0xa6,1] for r in rows[32:36]) and not rows[36][8]
    if name=='spi':
        assert [rows[i][7] for i in (16,32)]==[0x3c,0xc3]
        assert [rows[i][6] for i in range(0,32,2)]==[int(x) for x in f'{0xa55a:016b}']
        assert [i for i,r in enumerate(rows) if r[0]]==[0,16]
    if name=='i3c_tx':
        assert [i for i,r in enumerate(rows) if r[0]]==[0,40]
        assert [rows[i][1] for i in (32,36,72,76)]==[1,2,3,2]


def simulate(role,depth,items,lib=None,split=False):
    label=('split' if split else role)+str(depth)
    exe=OUT/(label+('.gl' if lib else '.rtl'))
    cmd=[TOOLS/'iverilog','-g2012','-s','trace_tb','-o',exe,HERE/'trace_tb.sv']
    if lib:
        cmd += ['-DMAPPED','-DFUNCTIONAL',OUT.parent/'area'/f'{label}.v',
                lib/'sg13cmos5l_udp.v',lib/'sg13cmos5l_stdcell.v']
    else:
        cmd += [f'-DROLE={"TSF".index(role)}',f'-DDEPTH={depth}',f'-DSPLIT={int(split)}',
                HERE/'phase_pe.sv',ROOT/'src/config_latch.v',ROOT/'src/config_block.v']
    # Defines must precede the testbench.
    cmd[6:]=sorted(cmd[6:],key=lambda v:not str(v).startswith('-D'))
    subprocess.run(cmd,check=True)
    path=OUT/f'{label}.in'
    lines=[]
    for _,program,stim in items:
        lines.extend(configure(role,depth,program))
        lines.extend(stim)
    path.write_text(''.join(f'{x:016x}\n' for x in lines))
    output=subprocess.check_output([TOOLS/'vvp',exe,f'+in={path}'],text=True)
    rows=[[int(v,16) for v in line.split()] for line in output.splitlines()]
    assert len(rows)==sum(len(stim) for _,_,stim in items)
    start=0
    for name,_,stim in items:
        if name in EXAMPLES:
            check(name,rows[start:start+len(stim)])
        start+=len(stim)
    return rows


def main(lib):
    OUT.mkdir(parents=True,exist_ok=True)
    for depth in (1,2,4,8,16):
        for role in 'TSF':
            items=[(n,EXAMPLES[n],v) for n,v in cases() if
                   (role=='F' or EXAMPLES[n][0]==role) and len(EXAMPLES[n][-1])<=depth]
            rng=random.Random(depth)
            ops=[Step(str(i),'WAIT',yes=str((i+1)%depth),emit=i%4) for i in range(depth)]
            items.append(('walk',(role,[],[],ops),[inputs() for _ in range(2*depth)]))
            if role=='F':
                ops=[Step('delay','DELAY','go',yes='tx'),Step('tx','XFER','go','edge',yes='delay',param=1)]
                if depth>=2:
                    items.append(('mix',(role,['go','edge'],[5,8],ops),[
                        inputs(ev=rng.randrange(4),clear=rng.randrange(100)==0,valid=rng.randrange(2),
                               tx=rng.randrange(65536),sample=rng.randrange(2),din=rng.randrange(2),
                               ready=rng.randrange(2)) for _ in range(1024)]))
            checks={}
            if role in 'SF' and depth==4:
                for name,program,stim,expected in [*bursts(inputs),*stress(inputs)]:
                    checks[name]=(sum(len(v) for _,_,v in items),len(stim),expected)
                    items.append((name,program,stim))
            rows=simulate(role,depth,items)
            for name,(start,size,expected) in checks.items():
                trace=rows[start:start+size]
                if name=='overrun':
                    assert [r[9] for r in trace]==[0,0,1,1]
                else:
                    assert not any(r[9] for r in trace)
                    assert [(r[0],r[2],r[3],r[6]) for r in trace]==expected,name
            assert [r[1] for r in rows[sum(len(v) for n,_,v in items if n in EXAMPLES):][:2*depth]]==[
                (i+1)%depth for i in range(2*depth)]
            if role=='F':
                assert rows==simulate(role,depth,items,split=True)
            if lib:
                assert rows==simulate(role,depth,items,lib)
                if role=='F':
                    assert rows==simulate(role,depth,items,lib,True)
            print(role,depth,len(rows),'edges passed',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--cells',type=Path)
    main(parser.parse_args().cells)

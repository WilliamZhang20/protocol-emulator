"""PE boundary tests for source-synchronous transmit and queue pressure."""
from program import Step

def bursts(inputs):
    program=('S',['go','fall'],[9],[Step('send','XFER','go','fall')])
    for offset in range(12):
        stim=[]
        expected=[]
        phase=offset
        for i in range(32):
            frame=(((i*73+0xa5)&255)<<1) | int(i!=31)
            for bit in range(9):
                for half in range(2):
                    phase=(phase+1)%12
                    for j in range(2+int(phase==0)):
                        fall=half==0 and j==0
                        launch=fall and bit==0
                        stim.append(inputs(ev=int(launch)+2*int(fall),valid=launch,tx=frame<<7))
                        expected.append((int(launch),int(launch and i!=0),1,(frame>>(8-bit))&1))
        stim.append(inputs(ev=2))
        expected.append((0,1,0,1))
        yield f'burst{offset}',program,stim,expected

def stress(inputs):
    program=('S',['go','edge'],[1],[Step('send','XFER','go','edge')])
    # A missing word stalls launch. A stalled receive prevents re-entry.
    stim=[inputs(ev=1),inputs(ev=1,valid=1),inputs(ev=2,sample=1,din=1,ready=0),
          inputs(ev=1,valid=1,ready=0),inputs(ev=1,valid=1),inputs(clear=1)]
    yield 'stall',program,stim,[(1,0,0,1),(1,0,1,0),(0,1,0,1),(0,0,0,1),(1,0,1,0),(0,0,0,1)]
    program=('S',['go','edge'],[1],[Step('recv','SHIFT','go','edge')])
    yield 'overrun',program,[inputs(ev=e,ready=0) for e in (1,2,1,0)],None

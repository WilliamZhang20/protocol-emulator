"""Inductive progress and concrete failure witnesses on production GRID12 RTL."""
import argparse
import tempfile

import z3 as z

from architecture.compiler.mapping import Actor, compile_array
from architecture.interconnect.fabric import TILES
from architecture.verification.formal_array import FrozenArray
from architecture.pe.isa import Step
from architecture.verification.prove_state import transition, prove


def local(yosys, role):
    fields = dict(pc=2, next_pc=2, dest=2, op=3, tag=4, next_pulse=4,
                  work=16, next_work=16, constants=48, arg=16)
    flags = 'rst_n run clear active next_active launch step pred din'
    if role != 1:
        flags += ' sample entering param_we'
    if role != 0:
        flags += ' issue room tx_valid tx_ready advance last fault next_fault rx_valid rx_ready late_end next_rx_valid'
        fields.update(bits_left=5, next_bits_left=5, rx_data=16, next_rx_data=16)
    fields.update(dict.fromkeys(flags.split(),1))
    solver, s = transition(yosys,role,fields)
    run = z.And(s['rst_n'],s['run'],z.Not(s['clear']))
    hold = z.And(s['next_pc']==s['pc'],s['next_pulse']==0)
    done = z.And(s['next_pc']==s['dest'],s['next_pulse']==s['tag'])
    wait = z.And(run,s['op']==0)
    prove(solver,z.And(wait,s['launch']),done,'WAIT accepts a one-cycle launch')
    prove(solver,z.And(wait,z.Not(s['launch'])),hold,'WAIT never invents an event')
    prove(solver,z.Not(z.And(s['run'],s['rst_n'])),
          z.And(s['next_pc']==0,s['next_pulse']==0,z.Not(s['next_active'])),'reset dominates launch')
    if role!=1:
        for op in (1,2,3,4,5):
            # Assume an uninterrupted interval. Correcting a clock, writing a
            # parameter or breaking a streak can intentionally increase its rank.
            active = z.And(run,s['op']==op,s['active'],z.Not(s['entering']),
                           z.Not(s['param_we']),s['work']!=0)
            if op==3:
                active = z.And(active,s['din']!=(z.Extract(31,31,s['constants'])==1))
            if op==4:
                active = z.And(active,z.Not(s['sample']),z.Not(s['din']))
            if op==5:
                prove(solver,z.And(active,s['pred']),done,'early timeout exit')
                active = z.And(active,z.Not(s['pred']))
            prove(solver,z.And(active,z.Not(s['step'])),
                  z.And(hold,s['next_work']==s['work'],s['next_active']),f'{op} stall')
            prove(solver,z.And(active,s['step'],s['work']!=1),
                  z.And(hold,s['next_active'],s['next_work']==s['work']-1),f'{op} decreases')
            expire = z.And(active,s['step'],s['work']==1)
            if op==1:
                # A coincident retrigger on a self-loop may coalesce the tag.
                expire = z.And(expire,z.Or(s['dest']!=s['pc'],z.Not(s['launch'])))
            prove(solver,expire,done,f'{op} expires')
    if role!=0:
        serial = z.And(run,z.Or(s['op']==6,s['op']==7))
        active = z.And(serial,s['active'])
        for advance in (False,True):
            rank = s['bits_left']
            prove(solver,z.And(active,z.UGT(rank,1),s['advance']==advance),
                  z.And(hold,s['next_active'],s['next_bits_left']==rank-int(advance)),
                  'frame rank')
        prove(solver,z.And(active,s['last']),
              z.And(s['next_pc']==s['dest'],s['next_pulse'] & s['tag']==s['tag']),
              'frame completion')
        prove(solver,z.And(active,s['last'],s['dest']!=s['pc']),
              z.And(z.Not(s['tx_ready']),z.Not(s['next_active'])),'no false reload')
        prove(solver,z.And(serial,s['rx_valid'],z.Not(s['rx_ready']),z.Not(s['late_end'])),
              z.And(s['next_rx_valid'],s['next_rx_data']==s['rx_data']),'preserve unread byte')
        prove(solver,z.And(serial,s['op']==6,z.Not(s['active']),s['issue'],
                           z.Not(s['room']),z.Not(s['fault'])),
              z.And(s['next_active'],z.Not(s['next_fault'])),
              'capture next frame while the previous result is held')
        prove(solver,z.And(active,s['last'],z.Not(s['room'])),s['next_fault'],
              'overflow is observable')
    print('PASS conditional operation progress and event priority','TSF'[role],flush=True)


def relay(name, site, events, program):
    return Actor(name,TILES[site],program,events=events,
                 exports=('pulse0','pulse1'),site=site)


def network(yosys):
    # Two actual routed PEs, northbound. Sender pulses on any
    # external edge. Receiver must arm first. The pulse is not a sticky flag.
    a = relay('sender',9,(('send',20),),(Step('fire','WAIT','send'),))
    b = relay('sink',1,(('arm',21),('byte',('sender',0))),
              (Step('idle','WAIT','arm',yes='take',emit=1),
               Step('take','WAIT','byte',yes='idle')))
    # An independent, deliberately non-terminating pair of PCs. Neither
    # transition produces the requested pulse1. A running PC need not progress.
    c = relay('spin',7,(('exit',22),),
              (Step('x','WAIT',pred='exit',yes='end',no='y'),
               Step('y','WAIT',yes='x'),Step('end','WAIT',emit=1)))
    image,_ = compile_array([a,b,c])
    with tempfile.TemporaryDirectory() as wd:
        def pc(p):
            return f'cell_block[{p}].programmable.tile.core.pc'
        r = FrozenArray(yosys,wd).specialize(image,
            ['rst_n','run','taps','events',pc(1),pc(7)])
        w = r.wire

        def tap(t,p,k=0):
            return z.Extract(4*p+k,4*p+k,w(t,'taps'))==1

        def event(t,k):
            return z.Extract(k,k,w(t,'events'))==1

        s = z.Solver()
        s.add(r.step(0),z.Not(w(0,'rst_n')))
        for t in (1,2,3):
            s.add(r.step(t),w(t,'rst_n'),w(t,'run'))
        prove(s,True,z.And(w(1,pc(1))==0,w(1,pc(7))==0,z.Not(tap(1,9))),'reset base')
        both = z.And(event(1,0),event(1,1))
        prove(s,both,z.And(w(2,pc(1))==1,tap(2,9),tap(3,1),w(3,pc(1))==0),
              'same-edge arm and sender launch')
        late = z.And(event(1,0),z.Not(event(1,1)),z.Not(event(2,0)),event(2,1))
        prove(s,late,z.And(tap(2,9),w(3,pc(1))==1,z.Not(tap(3,9)),z.Not(tap(3,1))),
              'counterexample: late arm loses a one-cycle pulse')
        s = z.Solver()
        s.add(r.step(0),w(0,'rst_n'),w(0,'run'))
        waiting = w(0,pc(1))==1
        prove(s,z.And(waiting,tap(0,9)),z.And(tap(1,1),w(1,pc(1))==0),'acceptance')
        prove(s,z.And(waiting,z.Not(tap(0,9)),z.Not(event(0,0))),
              z.And(w(1,pc(1))==1,z.Not(tap(1,9)),z.Not(tap(1,1))),
              'missed event, permanent wait without a retry')
        for i in (0,1):
            prove(s,z.And(w(0,pc(7))==i,z.Not(event(0,2))),
                  z.And(w(1,pc(7))==1-i,z.Not(tap(1,7,1))),'livelock witness')
        print('PASS routed handoff, lost-pulse deadlock and two-PC livelock witnesses')


if __name__=='__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--yosys',default='yosys')
    args = p.parse_args()
    for role in range(3):
        local(args.yosys,role)
    network(args.yosys)

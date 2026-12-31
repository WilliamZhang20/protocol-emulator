"""Inductive progress and concrete failure witnesses on production GRID12 RTL."""
import argparse
import tempfile

import z3 as z

from architecture.mesh.fabric import TILES
from architecture.verification.formal.array_model import FrozenArray
from architecture.verification.formal.prove_state import transition, prove, serial_config


def local(yosys, role):
    fields = dict(pc=2, next_pc=2, dest=2, op=3, tag=4, next_pulse=4,
                  work=16, next_work=16, constants=48, arg=16)
    flags = 'rst_n run clear active next_active launch step pred din'
    flags += ' sample entering param_we'
    if role != 0:
        flags += ' late_din issue room tx_valid tx_ready advance last fault next_fault rx_valid rx_ready late_end next_rx_valid'
        fields.update(policy=10, bits_left=5, next_bits_left=5, receive=16, rx_data=16, next_rx_data=16,
                      format=16, frame_events=4)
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
        cfg = serial_config(s)
        fixed = z.Or(s['op']==6,z.Extract(40,40,cfg)==0)
        length = z.Extract(4,0,s['arg'])
        invalid = z.Or(z.Extract(46,45,cfg)==3,
                       z.And(fixed,z.Or(length==0,z.UGT(length,16))))
        strict = z.Extract(9,9,s['policy']) == 1
        blocked = z.Or(s['active'], s['late_end'], z.Not(s['room']))
        prove(solver, z.And(serial, strict, blocked),
              z.And(z.Extract(0,0,s['frame_events']) == 0, z.Not(s['tx_ready'])),
              'occupied receive slot blocks frame admission')
        attempt = z.And(serial,z.Not(s['active']),s['launch'],s['room'],s['tx_valid'],
                        z.Not(z.And(strict,s['late_end'])))
        prove(solver,z.And(attempt,invalid),
              z.And(s['next_fault'],z.Not(s['next_active']),z.Not(s['tx_ready'])),
              'invalid serial format never consumes a word')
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
        final_sample = z.And(active,rank==1,z.Extract(7,7,s['format'])==1)
        prove(solver,z.And(final_sample,z.Not(s['sample'])),
              z.And(s['next_active'],s['next_bits_left']==1,s['next_work']==s['work']),
              'wait for final sample without underflow')
        prove(solver,z.And(final_sample,s['op']==6,s['last'],s['room'],
                           z.Extract(45,45,cfg)==0),
              z.And(s['next_rx_valid'],(z.Extract(0,0,s['next_rx_data'])==1)==s['din']),
              'SHIFT captures the terminating sample')
        prove(solver,z.And(run,s['rx_valid'],z.Not(s['rx_ready'])),
              z.And(s['next_rx_valid'],s['next_rx_data']==s['rx_data'],
                    z.Extract(3,2,s['frame_events'])==0),'preserve unread byte and alignment')
        delayed = z.And(s['op']==7, z.Extract(42,42,cfg)==1)
        pending = z.And(run,s['late_end'])
        result = (s['receive'] << 1) | z.If(s['late_din'], z.BitVecVal(1,16), z.BitVecVal(0,16))
        prove(solver,z.And(pending,s['room'],z.Or(delayed,z.Not(s['last']))),
              z.And(s['next_rx_valid'],s['next_rx_data']==result),
              'commit delayed input even on consecutive XFER completions')
        prove(solver,z.And(pending,z.Not(s['room'])),s['next_fault'],'delayed overrun')
        prove(solver,z.And(serial,s['op']==6,z.Not(s['active']),s['issue'],
                           z.Not(s['room']),z.Not(s['fault'])),
              z.And(s['next_active'],s['next_fault']==s['late_end']),
              'SHIFT may start while blocked, only a pending result can overflow')
        prove(solver,z.And(active,s['last'],z.Not(s['room'])),s['next_fault'],
              'overflow is observable')
    print('PASS conditional operation progress and event priority','TS'[role],flush=True)


def handoff_contract(r, pc, tap, event):
    """Refine the configured producer and consumer to a one-slot channel."""
    def state(t, armed=False, pending=False, ack=False):
        return z.And(r.wire(t, pc(9)) == 0, r.wire(t, pc(1)) == int(armed),
                     tap(t, 9) == pending, tap(t, 1) == ack)

    def inputs(t, arm, launch):
        return z.And(event(t, 1) == arm, event(t, 0) == launch)

    def running(t):
        return z.And(r.step(t), r.wire(t, 'rst_n'), r.wire(t, 'run'))

    # Induction includes rearming on the edge that observes completion.
    s = z.Solver()
    s.add(r.step(0))
    prove(s, z.Not(r.wire(0, 'rst_n')), state(1), 'reset cancels in-flight delivery')
    s.add(r.wire(0, 'rst_n'), r.wire(0, 'run'))
    ready = z.Or(state(0), state(0, ack=True))
    wait = state(0, armed=True)
    flight = state(0, armed=True, pending=True)
    for launch in (False, True):
        target = state(1, armed=True, pending=launch)
        prove(s, z.And(ready, inputs(0, True, launch)), target, 'arm and optional launch')
        prove(s, z.And(wait, inputs(0, False, launch)), target, 'wait for service')
    prove(s, z.And(ready, inputs(0, False, False)), state(1), 'retire acknowledgement')
    prove(s, z.And(flight, inputs(0, False, False)), state(1, ack=True), 'deliver once')

    # Start at any legal transaction boundary. Other array inputs stay symbolic.
    s = z.Solver()
    s.add(ready)
    bound = 3
    delay = z.Int('service_delay')
    for t in range(bound + 2):
        s.add(running(t), inputs(t, t == 0, delay == t))
    deadline = bound + 2
    for d in range(bound + 1):
        trace = [state(t, armed=t < d + 2, pending=t == d + 1, ack=t == d + 2)
                 for t in range(1, deadline + 1)]
        prove(s, delay == d, z.And(*trace), f'unique acknowledgement at edge {d + 2}')

    # An extra cycle of service latency misses the deadline. Without service,
    # the wait self-loop above extends the stalled prefix indefinitely.
    for d in (bound + 1, deadline):
        stalled = [z.Not(tap(t, 1)) for t in range(1, deadline + 1)]
        prove(s, delay == d, z.And(*stalled, state(deadline, armed=True, pending=d < deadline)),
              'deadline miss without bounded service')
    print('PASS inductive one-slot handoff, service 0..3, ACK 2..5 and two deadline misses')


def network(yosys):
    # Site 9 fires toward site 1. Site 7 spins until event 2.
    from architecture.verification.fixtures import vector
    image = vector('events')
    with tempfile.TemporaryDirectory() as wd:
        def pc(p):
            return f'cell_block[{p}].programmable.tile.core.pc'
        r = FrozenArray(yosys,wd).specialize(image,
            ['rst_n','run','taps','events',pc(1),pc(7),pc(9)])
        w = r.wire

        def tap(t,p,k=0):
            return z.Extract(4*p+k,4*p+k,w(t,'taps'))==1

        def event(t,k):
            return z.Extract(k,k,w(t,'events'))==1

        handoff_contract(r, pc, tap, event)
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
    for role in range(2):
        local(args.yosys,role)
    network(args.yosys)

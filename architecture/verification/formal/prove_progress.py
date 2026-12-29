"""Induction over completed SPI words on the actual configured GRID12 array."""
import argparse
from pathlib import Path
import tempfile

import z3 as z

from architecture.verification.check_array import ROOT
from architecture.mesh.fabric import TILES
from architecture.verification.formal.array_model import FrozenArray
from architecture.verification.fixtures import read
from architecture.verification.route_decode import input_origin


def bit(v, i):
    return z.Extract(i, i, v) == 1


def field(v, i, width):
    return z.Extract(i+width-1, i, v)


def core(site, name):
    kind = 'paired' if TILES[site] == 'L' else 'programmable'
    return f'cell_block[{site}].{kind}.tile.core.{name}'


class Transfer:
    def __init__(self, array, image, meta):
        self.f = image[852]-1
        assert image[853] == self.f+1 and TILES[self.f] == 'S'
        steps = next(iter(meta['functions'].values()))['steps']
        self.count = steps[2]['cell']
        assert [s['flag'] for s in steps if s['op']=='wait'] == [4*self.f+1, 4*self.f+2]
        def param(p, j):
            start = p*64 + 48 + j*2
            return int.from_bytes(image[start:start+2], 'little')
        self.desc, self.h, self.gap = [param(self.f, j) for j in range(3)]
        assert self.desc in (8, 200) and self.h in (5, 8) and self.gap == 4
        self.mode = int(self.desc == 200)
        clocks = [p for p in meta['placement'].values()
                  if TILES[p] == 'T' and p != self.count]
        self.clock, = [p for p in clocks if param(p, 0) == self.h]
        self.sample, = [p for p in clocks if p != self.clock]
        self.cs, self.open = sorted(p for p in meta['placement'].values() if TILES[p] == 'L')
        # Cut at edge_io outputs. Keep every unrelated event and every other
        # stream symbolic so an accidental route into this circuit is visible.
        selectors = [int.from_bytes(image[i:i+10], 'little') >> (10*j) & 1023
                     for i in range(856, 886, 10) for j in range(4)]
        def event(index):
            k, = [k for k,v in enumerate(selectors) if v & 0x11b == 24+index]
            return k
        self.begin, self.finish = [event(s['index']) for s in steps if s['op']=='fire']
        self.miso = input_origin(image,self.f,7)-20
        assert 0 <= self.miso < 12 and self.miso not in (self.begin, self.finish)
        signals = 'run rst_n param_we param_cell param_data seen_clear events taps seen tx_valid tx_ready tx_data rx_valid rx_ready rx_data fault'.split()
        for p in (self.cs, self.open):
            signals.append(core(p, 'q'))
        for p in (self.clock, self.sample, self.f, self.count):
            signals.extend(core(p,k) for k in 'pc active pulse work level'.split() if p != self.f or k != "level")
        for p in (self.clock, self.sample):
            signals.append(core(p, 'entering'))
        signals.extend(core(self.f,k) for k in 'format bits_left lead receive sample late_end'.split())
        self.r = array.specialize(image, signals)
        self.w = self.r.wire
        self.m = z.BitVec('more', 16)

    def reg(self, i, p, k):
        return self.w(i, core(p,k))

    def logic_state(self, i, site):
        # These images use Q0..5 for state. Leave the two registered LUT
        # cofactors unconstrained in the induction hypothesis.
        return field(self.reg(i, site, 'q'), 0, 6)

    def tap(self, i, p, k):
        return bit(self.w(i, 'taps'), 4*p+k)

    def port(self, i, k):
        return bit(self.w(i,k), self.f)

    def seen(self, i):
        return field(self.w(i,'seen'), 4*self.f, 4)

    def path(self, length, begin=None, finish=None, reset=False):
        self.solver = z.Solver()
        self.goals = []
        for i in range(length):
            self.solver.add(self.r.step(i), self.w(i,'run') == (not reset or i>0),
                            self.w(i,'rst_n') == (not reset or i>0),
                            self.w(i,'param_we') == (begin is not None and i==2),
                            self.w(i,'seen_clear') == (begin is not None and i==1),
                            bit(self.w(i,'events'), self.begin) == (i==begin),
                            bit(self.w(i,'events'), self.finish) == (i==finish))
        if begin is not None:
            self.solver.add(self.w(2,'param_cell') == self.count, field(self.w(2,'param_data'),16*((self.count%4)//2),16) == self.m)

    def expect(self, name, *claims):
        self.goals.append((name,z.And(*claims)))

    def check(self, label):
        if self.solver.check() != z.sat:
            raise AssertionError(f'{label}: unreachable precondition')
        self.solver.add(z.Not(z.And(*(c for _,c in self.goals))))
        status = self.solver.check()
        if status == z.sat:
            model = self.solver.model()

            def report(c):
                if z.is_and(c):
                    for child in c.children(): report(child)
                elif z.is_false(model.eval(c,model_completion=True)): print(str(c)[:110],flush=True)
            for _,cl in self.goals: report(cl)
            failed = [name for name,c in self.goals if z.is_false(model.eval(c,model_completion=True))]
            raise AssertionError((label, model.eval(self.m), failed[:6]))
        if status != z.unsat:
            raise AssertionError((label,status))

    def idle_clocks(self, i):
        return z.And(*(z.And(self.reg(i,p,'pc')==0, z.Not(self.reg(i,p,'active')),
                             z.Not(self.reg(i,p,'level')), self.reg(i,p,'pulse')==0,
                             z.Not(self.reg(i,p,'entering'))) for p in (self.clock, self.sample)))

    def boundary(self, i, more, busy):
        # Exactly the state needed at a word boundary. RX may still contain
        # the previous byte. The count is the number of words AFTER this one.
        f, c = self.f, self.count
        return z.And(self.idle_clocks(i), z.Or(self.logic_state(i, self.open)==17, z.And(more==0,self.logic_state(i, self.open)==33)),
                     self.logic_state(i, self.cs)==17, self.reg(i,c,'pc')==0,
                     self.reg(i,c,'active'), self.reg(i,c,'work')==more,
                     self.reg(i,c,'level')==(more==0), self.reg(i,f,'active')==busy,
                     self.reg(i,f,'pc')==0, self.reg(i,f,'pulse')==0,
                     z.Not(self.reg(i,f,'late_end')), z.Not(self.port(i,'fault')),
                     self.seen(i) & 14 == 0,
                     z.Implies(busy, z.And(self.reg(i,f,'format')==self.desc,
                                          self.reg(i,f,'bits_left')==8,
                                          self.reg(i,f,'lead')==(self.mode==1),
                                          self.reg(i,f,'receive')==0)))

    def rearmed(self, i):
        return z.And(self.idle_clocks(i), self.logic_state(i, self.cs)==2,
                     self.logic_state(i, self.open)==0, self.reg(i,self.f,'pc')==0,
                     z.Not(self.reg(i,self.f,'active')), self.reg(i,self.f,'pulse')==0,
                     z.Not(self.reg(i,self.f,'late_end')), z.Not(self.port(i,'fault')),
                     z.Not(self.port(i,'rx_valid')))

    def setup(self):
        self.path(6, begin=4, reset=True)
        self.expect('first word', self.boundary(6,self.m,False), z.Not(self.port(6,'rx_valid')))
        self.check('reset and begin')
        self.path(6, begin=4)
        self.solver.add(self.rearmed(0))
        self.expect('next transaction', self.boundary(6,self.m,False),
                    z.Not(self.port(6,'rx_valid')))
        self.check('rearm and begin')
        self.path(1)
        self.solver.add(self.rearmed(0))
        self.expect('idle stable', self.rearmed(1), self.seen(1)==self.seen(0),
                    z.Not(self.port(0,'tx_ready')))
        self.check('idle')

    def stalled(self):
        self.path(1)
        self.solver.add(self.boundary(0,self.m,False))
        room = z.Or(z.Not(self.port(0,'rx_valid')),self.port(0,'rx_ready'))
        take = z.And(room,self.port(0,'tx_valid'))
        self.expect('stall or restart', self.port(0,'tx_ready')==room,
                    self.boundary(1,self.m,take),
                    z.Implies(take,self.reg(1,self.f,'work')==field(self.w(0,'tx_data'),16*self.f,16)))
        self.check('TX stall')

    def word(self):
        h, f, m = self.h, self.f, self.m
        last = 1 + 16*h + 3*self.mode
        self.path(last+2)
        self.solver.add(self.boundary(0,m,True))
        # Even with same-edge reload the previous RX slot has a full
        # word time to drain. No assumption on readiness at the last edge.
        self.solver.add(z.Or(z.Not(self.port(0,'rx_valid')), *(self.port(i,'rx_ready') for i in range(last+1))))
        samples = [1+(2*j+1+self.mode)*h+3 for j in range(8)]
        for i in range(last+1):
            self.expect(f'clock/CS/sample {i}',
                        self.tap(i,self.clock,1)==(i>0 and ((i-1)//h)%2==1),
                        z.Not(self.tap(i,self.cs,1)), self.tap(i,f,3),
                        self.reg(i,f,'sample')==(i in samples), self.reg(i,f,'pulse')==0,
                        z.Not(self.port(i,'fault')))
            if i < last:
                pending = z.And(self.port(i,'rx_valid'), z.Not(self.port(i,'rx_ready')))
                self.expect(f'RX slot {i}', self.port(i+1,'rx_valid') == pending,
                            z.Implies(pending, field(self.w(i+1,'rx_data'),16*f,8) ==
                                      field(self.w(i,'rx_data'),16*f,8)))
                self.expect(f'no early reload {i}', z.Not(self.port(i,'tx_ready')))
        rx = z.Concat(*(z.Extract(self.miso,self.miso,self.w(i,'events')) for i in samples))
        end = last+1
        self.expect('byte delivered once', self.port(end,'rx_valid'), z.Not(self.port(end,'fault')),
                    field(self.w(end,'rx_data'),16*f,8)==rx, self.reg(end,f,'pulse')==1)
        self.expect('last-word decision', self.reg(end,f,'pc')==z.If(m==0,z.BitVecVal(1,2),z.BitVecVal(0,2)),
                    self.port(last,'tx_ready')==(m!=0))
        self.expect('last word quiescent', z.Implies(m==0,self.waiting(end+1)))
        again = z.Or(self.port(last,'tx_valid'), z.And(self.port(end,'rx_ready'),self.port(end,'tx_valid')))
        self.expect('inductive next word', z.Implies(m!=0,self.boundary(end+1,m-1,again)))
        # Accept at most one next word during completion and clock reset.
        accepted = self.port(last,'tx_valid')
        self.expect('reset edge', self.port(end,'tx_ready') == z.And(m!=0, z.Not(accepted),
                    self.port(end,'rx_ready')),
                    self.port(end+1,'rx_valid') == z.Not(self.port(end,'rx_ready')),
                    field(self.w(end+1,'rx_data'),16*f,8)==rx,
                    z.Implies(z.And(m!=0,again), self.reg(end+1,f,'work')==
                              z.If(accepted,field(self.w(last,'tx_data'),16*f,16),
                                   field(self.w(end,'tx_data'),16*f,16))))
        self.check('word')

    def tail(self):
        self.path(1)
        self.solver.add(self.waiting(0))
        self.expect('wait stable', self.waiting(1), z.Not(self.port(0,'tx_ready')),
                    self.port(1,'rx_valid')==z.And(self.port(0,'rx_valid'),z.Not(self.port(0,'rx_ready'))))
        self.check('wait for finish')
        hold = 1+self.h
        end = hold+1+self.gap
        self.path(end+1,finish=0)
        self.solver.add(self.waiting(0),z.Not(self.port(0,'rx_valid')))
        for i in range(end+2):
            self.expect(f'hold and gap {i}', self.idle_clocks(i), z.Not(self.tap(i,self.f,3)),
                        z.Not(self.port(i,'tx_ready')), z.Not(self.port(i,'rx_valid')),
                        self.tap(i,self.cs,1)==(i>=hold+2), self.tap(i,self.f,1)==(i==hold),
                        self.reg(i,self.f,'pulse')==(2 if i==hold else 4 if i==end else 0),
                        self.seen(i)==(1 if i<=hold else 3 if i<=end else 7))
        self.expect('rearmed', self.rearmed(end+1))
        self.check('release and return')

    def waiting(self,i):
        return z.And(self.idle_clocks(i), self.reg(i,self.f,'pc')==1,
                     z.Not(self.reg(i,self.f,'active')), self.reg(i,self.f,'pulse')==0,
                     self.logic_state(i, self.cs)==17, self.logic_state(i, self.open)==0,
                     z.Not(self.reg(i,self.f,'late_end')), self.seen(i)==1, z.Not(self.port(i,'fault')))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--yosys', default='yosys')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as wd:
        array = FrozenArray(args.yosys, wd)
        root = ROOT/'architecture/verification/vectors'
        total = 0
        for path in sorted(root.glob('compiled*sw/*.plan.json')):
            image, meta = read(path)
            if not any(image[64*i+30] & 192 for i,r in enumerate(TILES) if r=='S'):
                continue
            test = Transfer(array,image,meta)
            test.setup()
            test.stalled()
            test.tail()
            test.word()
            total += 1
            print('PASS',path.name,flush=True)
        assert total == 18, total

if __name__ == '__main__':
    main()

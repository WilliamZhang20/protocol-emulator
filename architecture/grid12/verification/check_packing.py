"""Prove the host-side preconditions of the two-phase delay transform on examples."""
from collections import Counter
import unittest

from architecture.grid12.compiler.mapping import Actor, compile_array
from architecture.grid12.interconnect.fabric import Congestion, TILES
from architecture.grid12.pe.isa import Step
from architecture.grid12.compiler.phases import delay_pairs


class DelayPairTests(unittest.TestCase):
    def setUp(self):
        self.timers = {3: (8, 8, 0, 0), 4: (4, 4, 0, 0)}
        self.sources = {3: [20, ('3', 0), 0], 4: [('3', 0), ('4', 0), 0]}
        self.uses = Counter()
        self.writes = set()
        self.steps = [dict(op='fire', index=0), dict(op='wait', flag=12),
                      dict(op='wait', flag=16)]
        self.functions = {'transfer': dict(steps=self.steps)}

    def pairs(self):
        return list(delay_pairs(self.timers, self.sources, self.uses, self.functions,
                                self.writes, {20: 0}.get))

    def test_sequential(self):
        self.assertEqual(self.pairs(), [(3, 4)])

    def test_other_caller_can_overlap(self):
        self.functions['restart'] = dict(steps=self.steps[:1])
        self.assertEqual(self.pairs(), [])

    def test_intervening_event(self):
        self.steps.insert(2, dict(op='fire', index=1))
        self.assertEqual(self.pairs(), [])

    def test_live_state(self):
        self.uses['4', 1] = 1
        self.assertEqual(self.pairs(), [])

    def test_mutable_interval(self):
        self.writes.add(3)
        self.assertEqual(self.pairs(), [])

    def test_no_host_schedule(self):
        self.functions.clear()
        self.assertEqual(self.pairs(), [])


class CapabilityTests(unittest.TestCase):
    def test_sync_clock(self):
        clock = Actor('sync', 'T', (Step('clk', 'CLOCK'),), (4, 4, 1), sample=20)
        self.assertEqual(TILES[compile_array([clock])[1]['sync']], 'T')
        self.assertFalse(clock.fits('F'))
        with self.assertRaises(ValueError):
            Actor('sync', 'F', clock.program, clock.constants, sample=20).encode()

    def test_coded_placement(self):
        man = Actor('man', 'S', (Step('tx', 'XFER'),), (8, 0, 0xc000))
        self.assertEqual(TILES[compile_array([man])[1]['man']], 'S')
        self.assertTrue(man.fits('F'))
        with self.assertRaisesRegex(ValueError, 'Manchester and NRZI'):
            Actor('both', 'S', man.program, (8, 0, 0x6000)).encode()
        with self.assertRaises(Congestion):
            compile_array([Actor('sync', 'T', (Step('clk', 'CLOCK'),), (4, 4, 1),
                                 sample=20, site=TILES.index('F'))])

    def test_mixed_flexible_program(self):
        actor = Actor('mix', 'F', (Step('wait', 'DELAY', yes='tx'),
                                   Step('tx', 'XFER', param=1, yes='wait')),
                      (4, 8, 0xb000), sample=20)
        self.assertEqual(TILES[compile_array([actor])[1]['mix']], 'F')


if __name__ == '__main__':
    unittest.main()

"""Prove the host-side preconditions of the two-phase delay transform on examples."""
from collections import Counter
import unittest

from .packing import delay_pairs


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


if __name__ == '__main__':
    unittest.main()

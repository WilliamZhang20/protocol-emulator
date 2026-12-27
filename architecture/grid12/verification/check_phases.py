"""Structural checks in addition to black-box replay of the compiled plans."""
from collections import Counter
from dataclasses import replace
from copy import deepcopy
from unittest import TestCase, main
from unittest.mock import patch

from architecture.grid12.compiler import phases
from architecture.grid12.interconnect.fabric import Congestion, TILES
from architecture.grid12.pe.isa import OPS, WIDTH, Step
from architecture.grid12.compiler.mapping import Actor
from architecture.grid12.fixtures import ROOT, read


class ScheduleTests(TestCase):
    def setUp(self):
        self.image, self.meta = read(ROOT / 'compiled_sw/spi.mesh_3x4_temporal.hex')
        self.interface = deepcopy(self.meta)
        self.steps = self.interface['functions']['transfer']['steps']
        # Express the host waits before the two delays share the stream PE.
        self.steps[6]['flag'], self.steps[7]['flag'] = 20, 48

    def candidates(self):
        counter = str(self.steps[2]['cell'])
        actors = [
            Actor('9', 'S', (Step('frame', 'XFER', 'start', 'advance'),), (8,),
                  (('start', 20), ('advance', 21)), exports=('pulse0', 'pulse0', 'serial', 'active')),
            Actor(counter, 'T', (Step('words', 'COUNT', param=3),),
                  events=(('edge', ('9', 0)),), clear=20),
            phases.delay_actor('5', 24, 8, 4),
        ]
        return (actors, [9, 9, 15, 15], self.interface, {5: 12},
                {20: 0, 24: 1}.get, Counter({('12', 0): 1}))

    def test_conditional_loop_and_observers(self):
        image, meta = self.image, self.meta
        flag1, flag2 = [s['flag'] for s in meta['functions']['transfer']['steps'] if s['op']=='wait']
        site = flag1 // 4
        self.assertEqual((TILES[site], flag1 % 4, flag2), ('F', 1, 4*site+2))
        base = site * 64
        self.assertEqual(image[base+30] >> 6, 3)
        code = int.from_bytes(image[base:base+10], 'little')
        rows = [(code >> (WIDTH*i)) & ((1 << WIDTH)-1) for i in range(3)]
        self.assertEqual([OPS[row >> 17] for row in rows], ['XFER', 'DELAY', 'DELAY'])
        self.assertGreater((rows[0] >> 8) & 7, 1)
        self.assertEqual([(row >> 6) & 3 for row in rows], [1, 2, 0])
        self.assertEqual((rows[0] >> 4) & 3, 0)
        self.assertEqual([row & 3 for row in rows], [0, 1, 2])

    def test_congestion_restores_original_graph(self):
        fused, fallback = phases.schedules(*self.candidates())
        self.assertEqual(len(fused.actors)+1, len(fallback.actors))
        with patch.object(phases, 'compile_array', side_effect=[Congestion('busy'), (b'', {})]):
            self.assertIs(phases.place([fused, fallback])[2], fallback)
        with patch.object(phases, 'compile_array', side_effect=ValueError('bad encoding')):
            with self.assertRaisesRegex(ValueError, 'bad encoding'):
                phases.place([fused, fallback])

    def test_incompatible_lifetimes(self):
        actors, endpoints, interface, pairs, event, uses = self.candidates()
        first, second = next(iter(pairs.items()))
        def check(graph=actors, consumers=uses):
            self.assertEqual(len(list(phases.schedules(graph, endpoints, interface, pairs,
                                                       event, consumers))), 1)
        check(consumers=uses + Counter({(str(second), 0): 1}))
        check([replace(a, constants=(8, 256)) if a.name == str(first) else a for a in actors])
        check([replace(a, clear=20) if a.name == str(endpoints[0]) else a for a in actors])
        interface['streams'] = {'external': {'port': 'reader'}}
        check()
        interface['streams'] = {}
        self.steps[4]['count'] = 1
        check()

    def test_no_host_contract_no_speculation(self):
        self.interface['functions'] = {}
        self.assertFalse(next(phases.schedules(*self.candidates())).routes)


if __name__ == '__main__':
    main()

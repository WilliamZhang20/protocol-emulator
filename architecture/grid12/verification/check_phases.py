"""Structural checks in addition to black-box replay of the compiled plans."""
from collections import Counter
from dataclasses import replace
from pathlib import Path
from unittest import TestCase, main
from unittest.mock import patch
import json

from architecture.grid12.compiler import phases
from architecture.grid12.interconnect.fabric import Congestion, TILES
from architecture.grid12.pe.isa import OPS, WIDTH
from architecture.grid12.compiler.lower import lower

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / 'experiments/grid_fabric/reorg/grid15'


class ScheduleTests(TestCase):
    def setUp(self):
        path = next((FIXTURES / 'compiled_sw').glob('spi.*.hex'))
        self.vector = sum(int(word, 16) << (32*i) for i, word in enumerate(path.read_text().split()))
        self.interface = json.loads(path.with_suffix('.mesh.json').read_text())
        self.steps = self.interface['functions']['transfer']['steps']

    def candidates(self):
        original = phases.schedules
        with patch.object(phases, 'schedules', wraps=original) as capture:
            lower(self.vector, self.interface)
        return capture.call_args.args

    def test_conditional_loop_and_observers(self):
        image, meta = lower(self.vector, self.interface)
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

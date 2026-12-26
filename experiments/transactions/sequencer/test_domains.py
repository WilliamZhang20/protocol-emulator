"""Regression checks for physical domains and host-visible PE moves."""
import json
import unittest
from unittest.mock import patch

from bindings import rebind_functions
from floorplan import configure, plugin
from locality import assignments, choose, cost, track_requests, HUB
from migrate import encode, read
from test_grid import FIXTURES
from uniform import ROOT


class DomainTests(unittest.TestCase):
    def test_dma_ownership(self):
        image = encode(read(next(FIXTURES.glob('spi.*.hex'))))
        uses = list(assignments(image))
        self.assertEqual(cost(uses, {c:c for c in HUB}), 2)
        new, mapping = choose(image,{})
        self.assertEqual(cost(uses,mapping), 0)
        self.assertTrue(track_requests(new))
        self.assertEqual(list(assignments(new)), [(mapping[c],b,s,f) for c,b,s,f in uses])

    def test_congestion_keeps_legal_placement(self):
        image = encode(read(next(FIXTURES.glob('spi.*.hex'))))
        from exact import NoRoute
        with patch('locality.solve',side_effect=NoRoute()):
            new,mapping = choose(image,{})
        self.assertEqual(new,image)
        self.assertTrue(all(c==d for c,d in mapping.items()))

    def test_host_tracks_timer_and_live_parameters(self):
        mapping = {4:8, 8:4}
        steps = [dict(op='wait',flag=32),dict(op='param',cell=4),dict(op='wait',flag=15)]
        meta = {'functions':{'tx':{'steps':steps}}}
        rebind_functions(meta,mapping)
        self.assertEqual([steps[0]['flag'],steps[1]['cell'],steps[2]['flag']],[16,8,15])
        with self.assertRaisesRegex(ValueError,'eliminated'):
            rebind_functions(meta,{4:None})

    def test_macro_and_crc_placement(self):
        cfg = json.loads((ROOT/'src/config.json').read_text())
        cfg['VERILOG_FILES'] = []
        original = list(cfg['MANUAL_GLOBAL_PLACEMENTS'].values())
        configure(cfg)
        self.assertCountEqual(original,cfg['MANUAL_GLOBAL_PLACEMENTS'].values())
        sites = {z['name']:z.get('site') for z in json.loads(cfg['MESH_SEED_ZONES'])}
        self.assertEqual((sites['crc_strip'], sites['aux_crc']), (7,3))
        self.assertEqual(sites['adapter7'],6)
        compile(plugin(),'odb_mesh_regions.py','exec')


if __name__ == '__main__':
    unittest.main()

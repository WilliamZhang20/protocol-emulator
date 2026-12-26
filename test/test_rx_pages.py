"""Safety checks for the production GRID15 raw RX page allocator."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.rx_pages import bind_pages, MASK_BYTE


class PageTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.stem = Path(tmp.name) / 'program'
        self.streams = {'a': {'port': 'writer2'}, 'b': {'port': 'host', 'cell': 13}}
        self.dma = (1 << 29) | (7 << 21) | (6 << 13)

    def prepare(self, counts=(128, 128), stale=False):
        self.stem.with_suffix('.mesh.json').write_text(json.dumps({
            'streams': self.streams, 'dma_buffers': {'writer2': {'base': 1536, 'bytes': 512}}}))
        steps = [{'op': 'read', 'target': {'stream': name}, 'count': count}
                 for name, sizes in [('a', counts), ('b', [256])] for count in sizes]
        self.stem.with_suffix('.plan.json').write_text(json.dumps({'tests': [{'steps': steps}]}))
        words = [0] * 277
        words[243] = self.dma
        self.stem.with_suffix('.hex').write_text(''.join(f'{w:08x}\n' for w in words))
        ops = [{'op': 'write', 'addr': 8192, 'value': 0}]
        for i, byte in enumerate((self.dma ^ int(stale)).to_bytes(4, 'little')):
            if byte:
                ops.append({'op': 'write', 'addr': 4096 + 243 * 4 + i, 'value': byte})
        ops.append({'op': 'write', 'addr': 8192, 'value': 1})
        self.stem.with_suffix('.load.json').write_text(json.dumps({'load': ops}))

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.stem.parent.iterdir()}

    def test_exact_capacity_and_idempotence(self):
        self.prepare()
        self.assertTrue(bind_pages(self.stem))
        files = self.snapshot()
        self.assertEqual(int(files['program.hex'].split()[82], 16), 0x1200)
        self.assertEqual(json.loads(files['program.load.json'])['load'][1],
                         {'op': 'write', 'addr': 4096 + MASK_BYTE, 'value': 0x12})
        self.assertEqual(json.loads(files['program.mesh.json'])['streams']['b']['page'], 1)
        self.assertFalse(bind_pages(self.stem))
        self.assertEqual(files, self.snapshot())

    def test_keep_host(self):
        for counts in ((128, 129), (0,), (None,), (-1,), (True,)):
            self.prepare(counts)
            files = self.snapshot()
            self.assertFalse(bind_pages(self.stem))
            self.assertEqual(files, self.snapshot())
        self.streams['c'] = {'port': 'host', 'cell': 9}
        self.prepare()
        self.assertFalse(bind_pages(self.stem))

    def test_reject_inconsistent_images_before_writing(self):
        for cell, stale in ((13, True), (7, False), (0, False)):
            self.streams['b']['cell'] = cell
            self.prepare(stale=stale)
            files = self.snapshot()
            with self.assertRaises(ValueError):
                bind_pages(self.stem)
            self.assertEqual(files, self.snapshot())

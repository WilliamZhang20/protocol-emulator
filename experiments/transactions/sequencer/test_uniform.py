"""Checks for the uniform site config and physical route migration."""
import tempfile
import unittest
from pathlib import Path

from uniform import ROOT, LAYOUT, LOGIC, generate
from migrate import encode, read
from local import put
from routing import POSITION, endpoint
from test_grid import FIXTURES


class UniformGrid(unittest.TestCase):
    def test_layout(self):
        self.assertEqual(sorted(LAYOUT), list(range(15)))
        self.assertEqual([POSITION[c] for c in LOGIC], [0,2,12,14])
        self.assertEqual([POSITION[c] for c in (3,4)], [7,3])

    def test_shared_timer(self):
        # Unpaired T5 uses standalone timer mode. Preserve phase correction.
        base = 512*5
        v = (0x0f00030021000f << (base+368)) | (0xffff << (7680+109))
        new = encode(v) >> base
        self.assertEqual(new >> 160 & 0xffffffff, 0x0021000f)
        self.assertEqual(new >> 224 & 3, 1)
        self.assertEqual(new >> 400 & 0xffffffff, 0x1f300f03)

    def test_private_clock(self):
        v = read(next(FIXTURES.glob('combo_sfull64_spi1h5.*.hex')))
        image = encode(v)
        clocks = [image >> (512*c) for c in (6,7,9,10,13)]
        local = [site for site in clocks if site >> 160 & 0xffff]
        self.assertTrue(local)
        for site in local:
            self.assertFalse(site >> 224 & 1)
            self.assertEqual(site >> 197 & 31, 0)
            self.assertTrue(site >> 176 & 0xffff)

    def test_crc_and_return_are_distinct(self):
        self.assertEqual(endpoint(4*512+32), (3,'normal'))
        self.assertEqual(endpoint(3*512+64), (7,'crc'))
        self.assertEqual(endpoint(7*512+32), (11,'return'))

    def test_split_taps_are_guarded(self):
        with self.assertRaisesRegex(ValueError, 'split driver'):
            encode(put(0,330*8+7,1,1))

    def test_logic_and_timer_cores_unchanged(self):
        (ROOT/'build').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT/'build') as temp:
            dest = Path(temp)/'chip'
            generate(dest)
            for name in ('logic_pe.v','tile_logic.v','timer_pe.v'):
                self.assertEqual((dest/'src'/name).read_bytes(), (ROOT/'src'/name).read_bytes())
            mesh = (dest/'src/mesh.v').read_text()
            self.assertEqual(mesh.count('tile_sequencer #'),1)
            self.assertNotIn('tile_timer #',mesh)


if __name__ == '__main__':
    unittest.main()

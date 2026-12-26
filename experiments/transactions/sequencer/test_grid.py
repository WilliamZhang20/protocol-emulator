"""Static safety checks for the experimental GRID15 migration."""
import unittest

from migrate import encode
from paths import ROOT
from fusion import pairs, fuse, read
from local import EDGE, put
from relocate import TIMER_MASK, unit_counter

FIXTURES = ROOT/'experiments/grid_fabric/reorg/grid15/compiled_sw'


class TestMigration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = read(next(FIXTURES.glob('combo_sfull64_spi1h5.*.hex')))
        cls.sh, cls.timer, cls.pace = next(pairs(cls.image))

    def test_private_clock(self):
        new = fuse(self.image)
        self.assertEqual(new >> (512*self.timer) & TIMER_MASK, 0)
        self.assertEqual(new >> (512*self.sh+96) & 0x1ffff, self.pace)
        self.assertEqual(fuse(new), new)

    def test_shared_pad(self):
        v = put(self.image, EDGE+40, 6, 1)
        v = put(v, EDGE+52, 6, 4*self.timer+2)
        self.assertNotIn(self.timer, [t for _,t,_ in pairs(v)])

    def test_requires_static_periodic_mode(self):
        for offset, value in [(368, 0), (384, 256), (400, 3)]:
            v = put(self.image, 512*self.timer+offset, 16, value)
            self.assertNotIn(self.timer, [t for _,t,_ in pairs(v)])

    def test_counter_requires_unit_limit(self):
        self.assertIsNone(unit_counter(0x400010002 << (512*14+368)))

    def test_usb_timer_moves(self):
        v = read(next(FIXTURES.glob('usb_device_in.*.hex')))
        self.assertTrue(v >> (512*14) & TIMER_MASK)
        self.assertEqual(encode(v) >> (512*14) & TIMER_MASK, 0)


if __name__ == '__main__':
    unittest.main()

"""Compact GRID15 constraints and firmware-visible placement."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from migrate import encode, read
from uniform import generate, ROOT
from capabilities import supports, validate, SERIAL, TIMERS
from test_grid import FIXTURES


class CompactTests(unittest.TestCase):
    def test_mode_and_pacing(self):
        self.assertEqual(set(TIMERS) & set(SERIAL), {5})
        v = sum(1 << (512*c+224) for c in TIMERS)
        self.assertEqual(validate(v), v)
        for c in (3, 4, 6, 7, 8, 9, 10, 11, 12, 13):
            with self.assertRaisesRegex(ValueError, f'Q{c}$'):
                validate(v ^ (1 << (512*c+224)))
        for timing in (256, 256 << 16):
            wide = timing << (512*5+160)
            self.assertTrue(supports(wide, 5, 5))
            self.assertFalse(supports(wide, 5, 7))
        self.assertTrue(supports(0x00ff00ff << (512*5+160), 5, 7))

    def test_placements(self):
        for path in FIXTURES.glob('*.hex'):
            with self.subTest(name=path.name):
                validate(encode(read(path)))

    def test_physical_profile(self):
        from floorplan import configure
        src = json.loads((ROOT/'src/config.json').read_text())
        src['VERILOG_FILES'] = []
        lean = configure(src, lean=True)
        self.assertEqual(lean['GRT_DESIGN_REPAIR_MAX_WIRE_LENGTH'], 800)
        self.assertEqual(lean['PL_RESIZER_HOLD_SLACK_MARGIN'], 0.08)
        self.assertEqual(lean['GRT_RESIZER_HOLD_SLACK_MARGIN'], 0.15)

    def test_generated_profile(self):
        with TemporaryDirectory(dir=ROOT/'build') as stage:
            chip = Path(stage)/'chip'
            generate(chip, compact=True)
            self.assertTrue((chip/'compact.target').is_file())
            self.assertIn('.SERIAL(c == 5', (chip/'src/mesh.v').read_text())

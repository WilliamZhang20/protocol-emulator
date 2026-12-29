"""Decode frozen switch settings for every PE tap, edge and GPIO input."""
import json
import unittest

from architecture.verification.fixtures import ROOT
from architecture.mesh.fabric import EDGE, IO_EVENTS, IO_SITES, SITES, SWITCH_BASE, SWITCH_BYTES, Tap
from architecture.verification.route_decode import origin


class Checks(unittest.TestCase):
    def test_switch_sources(self):
        observed = set()
        for line in (ROOT / "routes.jsonl").read_text().splitlines():
            switches, probes = json.loads(line)
            image = bytearray(SWITCH_BASE + len(SITES)*SWITCH_BYTES)
            for offset, value in switches:
                image[SWITCH_BASE + offset] = value
            for dst, selector, source in probes:
                if isinstance(source, list):
                    source = Tap(*source)
                self.assertEqual(origin(image, dst, selector), source)
                observed.add((source, dst))
                if source in IO_EVENTS and dst not in IO_SITES:
                    self.assertIn(selector, range(6, 20))
                    with self.assertRaisesRegex(ValueError, "disconnected"):
                        origin(image, dst, source)
        taps = [Tap(site, pin) for site in SITES for pin in range(4)]
        self.assertEqual(observed, {(src, dst) for src in (*taps, *EDGE, *IO_EVENTS) for dst in SITES})


if __name__ == "__main__":
    unittest.main()

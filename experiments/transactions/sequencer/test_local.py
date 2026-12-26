"""Locality, binding, and cost-saving configuration limits."""
import unittest
from uniform import LAYOUT
from clusters import GROUPS, HUB, validate_layout
from pack import compact
from local import put
from rotate import placement

# Disable unused stream clients. A disabled endpoint has ID 15.
EMPTY = (0xffff << (7680+109)) | (1 << (7680+125))


class LocalStreams(unittest.TestCase):
    def test_star_radius(self):
        validate_layout()
        self.assertEqual(len(GROUPS),5)
        self.assertEqual(set(HUB),set(LAYOUT)-{0,1,2,14})
        for _,(center,clients) in GROUPS.items():
            for c in clients:
                self.assertIn(abs(LAYOUT.index(c)-LAYOUT.index(center)), (0,1,5))

    def test_simultaneous_local_rx_tx(self):
        image = compact(put(put(EMPTY,7680+109,4,7),7680+121,4,5))
        self.assertEqual(image >> (7680+109) & 15,7)
        self.assertEqual(image >> (7680+121) & 15,7)
        self.assertEqual(image >> (7*512+226) & 15,2)

    def test_two_writers_cannot_take_one_adapter(self):
        with self.assertRaisesRegex(ValueError,'same local stream'):
            compact(put(put(EMPTY,7680+109,4,9),7680+117,4,11))

    def test_all_ports_rotate(self):
        maps = [placement(n) for n in range(11)]
        for role in (10,13):
            self.assertEqual({m[role] for m in maps},set(HUB))
        for m in maps:
            for clients in ((13,5,6),(10,7,9)):
                self.assertEqual(len({HUB[m[c]] for c in clients}),3)

    def test_invalid_clock_profile(self):
        for mode,phase in ((0x103,15),(3,240)):
            v = EMPTY | ((1<<224 | mode<<400 | phase<<416 | 33<<176) << (512*3))
            with self.assertRaisesRegex(ValueError,'phase correction'):
                compact(v)

    def test_invalid_serial_roles(self):
        for offset,code in ((384,1),(384,0x180),(400,2),(416,0x80)):
            with self.assertRaisesRegex(ValueError,'noncanonical'):
                compact(EMPTY | (code << (512*3+offset)))


if __name__ == '__main__':
    unittest.main()

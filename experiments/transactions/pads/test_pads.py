"""Negative cases matter because the new selectors share a bitstream footprint."""
from itertools import product
from random import Random
from unittest import TestCase, main

from study import PAIRS, pack
from verify import verify


def image(pairs):
    value = 0
    for i,(data,enable) in enumerate(pairs):
        base = 996*8+80*(i//2)
        value |= 1 << (base+40+6*(i%2))
        value |= (data | enable<<6) << (base+52+12*(i%2))
    return value


class TestPads(TestCase):
    def test_repeated_sources(self):
        for s in range(62):
            for d,e in product((0,1,s),repeat=2):
                for mode in ('hybrid','shared','pairs','border'):
                    verify(image([(d,e)]*6),mode)

    def test_capacity(self):
        # Six independent sources fit shared. A fifth source confined to the
        # top row cannot borrow either of the other row-local selectors.
        six=image([(i,1) for i in range(2,8)])
        verify(six,'shared')
        self.assertIsNone(pack(six,'hybrid'))
        seven=image([(2,8)]+[(i,1) for i in range(3,8)])
        for mode in ('shared','hybrid','border'):
            self.assertIsNone(pack(seven,mode))

    def test_enable_conflicts(self):
        for a,b in PAIRS:
            pairs=[(0,1)]*6
            pairs[a]=(2,12)
            pairs[b]=(3,13)
            self.assertIsNone(pack(image(pairs),'pairs'))
            pairs[b]=(3,12)
            verify(image(pairs),'pairs')

    def test_local_ports(self):
        from local import ports, OFFSETS
        taps = ports()
        self.assertEqual(sorted(taps.values()), list(range(12)))
        for (p, k) in taps:
            from local import STEP, PORTS
            self.assertNotIn((p-STEP[PORTS[k]], k), OFFSETS)
            self.assertFalse(p % 5 == 0 and k < 3)

    def test_local_round_trip(self):
        from local import event_offset, sinks
        from check_local import check
        v = image([(2, 5), (25, 1), (3, 1)])
        for i, site in enumerate((0, 3, 7, 14)):
            v |= (20+i) << next(sinks(site))
            v |= (17+i) << event_offset(i)
        new = pack(v, 'local')
        check(v, new)
        with self.assertRaises(ValueError):
            check(v, new ^ (1 << next(sinks(0))))

    def test_northwest_event_forwarding(self):
        from local import OFFSETS, event_offset, sinks
        from check_local import check
        for site in range(15):
            off = next(sinks(site))
            v = (20 << off) | (37 << event_offset(0))
            new = pack(v, 'northwest')
            check(v, new, northwest=True)
            if site % 5 < 2:
                self.assertIn((new >> off) & 31, range(20, 24))
            else:
                self.assertIn((new >> off) & 31, range(6, 20))
                paths = [(p, k) for (p, k), shift in OFFSETS.items()
                         if new >> shift & 8 and k < 3]
                self.assertEqual(len(paths), 1)
                self.assertLess(paths[0][0] % 5, 2)

    def test_northwest_keeps_stream_events(self):
        from local import OFFSETS, event_offset, sinks
        from check_local import check
        # L0 forwards a stream event east on track zero. A second event
        # needs a different track to reach the far end of the row.
        v = (5 << OFFSETS[0, 0]) | (6 << next(sinks(1)))
        v |= (23 << next(sinks(4))) | (43 << event_offset(3))
        new = pack(v, 'northwest')
        check(v, new, northwest=True)
        self.assertEqual(new >> OFFSETS[0, 0] & 15, 5)
        with self.assertRaises(ValueError):
            check(v, new ^ (1 << OFFSETS[0, 0]), northwest=True)

    def test_random_fields(self):
        rng=Random(789)
        for _ in range(500):
            signals=[0,1]+rng.sample(range(2,62),6)
            v=image([(rng.choice(signals),rng.choice(signals)) for _ in range(6)])
            verify(v,'shared')
            for mode in ('hybrid','border','pairs'):
                if pack(v,mode) is not None:
                    verify(v,mode)


if __name__=='__main__':
    main()

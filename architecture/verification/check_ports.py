"""Reference checks shared by both memory port layouts."""
from itertools import product


def check_memory(name, call):
    if name == "local_rx_error":
        for row, fault, valid in product(range(8), range(8), range(2)):
            assert call(row, fault, valid) == (valid and bool(row & fault))
    elif name == "local_descriptor":
        for bank, rst, start, active, err, done in product(range(2), repeat=6):
            for base in (0, 1022, 1023, 1024, 2047):
                for length in (0, 1, 2, 1024, 2047):
                    invalid = not (bank * 1024 <= base < base + length <= (bank + 1) * 1024)
                    launch = start and not active and not invalid
                    busy = launch or active and not done
                    finish = (active and done) or (start and not active and invalid)
                    failed = invalid if start and not active else err
                    assert call(rst, bank, start, base, length, active, err, done) == (
                        (launch | busy << 1 | finish << 2 | failed << 3) if rst else 0
                    )
    elif name == "local_row":
        for bank in range(2):
            for site in range(16):
                signals = 1 | 3 << 3 | 6 << 6
                assert call(bank, site, signals) == dict(
                    zip(range(1 + 3 * bank, 13, 4), (9, 19, 38))
                ).get(site, 0)
    elif name == "local_route":
        for i in range(14):
            for selector in range(16):
                assert call(1 << i, selector * 0x111) == (7 if selector in (1, i + 2) else 0)
    elif name == "local_transmit":
        for enabled, run, start, valid, advance in product(range(2), repeat=5):
            for width in (1, 5, 8):
                for pos in range(8):
                    live = enabled and run and valid and not start
                    fire = live and advance
                    pop = fire and (pos + 1 == width or pos == 7)
                    after = 0 if start or not enabled or pop else pos + fire
                    assert call(enabled, run, start, valid, advance, 0xB6, width, pos) == (
                        after | pop << 3 | (live and (0xB6 >> (7 - pos) & 1)) << 4 | live << 5
                    )
    elif name == "local_receive":
        for enabled, run, start, advance, data, ready, full in product(range(2), repeat=7):
            for pos in range(8):
                room = enabled and not start and run and (ready or not full)
                take = room and advance
                after = (pos + take) % 8
                word = (0x5A * 2 + data) if take else 0x5A
                pending = (full and not ready) or (take and pos == 7)
                expected = after | word << 3 | pending << 11 | room << 12
                assert call(enabled, run, start, advance, data, ready, pos, 0x5A, full) == (
                    expected if enabled and not start else 0
                )
    elif name == "local_expose":
        for r, w, p in product((0, 1, 2, 4), repeat=3):
            expected = sum(
                ((7 if r >> i & 1 else 0) | (8 if (w | p) >> i & 1 else 0)) << (4 * i)
                for i in range(3)
            )
            assert call(r, 1, 1, 1, w, 1, p, 1) == expected
    elif name == "local_feed":
        for valid, packed, suffix in product(range(2), repeat=3):
            assert call(valid, 0xAB, packed, suffix, 0x34, 6) == (
                (0x34 if suffix else 0xAB)
                | (6 if packed else 8) << 8
                | (suffix or (valid and not packed)) << 12
            )
    else:
        raise AssertionError(name)

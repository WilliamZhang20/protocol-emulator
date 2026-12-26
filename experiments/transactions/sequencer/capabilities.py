"""Shared compact target description for RTL generation and placement."""

TIMERS = (3, 4, 5, 8, 11, 12)
SERIAL = (5, 6, 7, 9, 10, 13)


def tile_parameters():
    def matches(sites):
        return ' || '.join(f'c == {site}' for site in sites)
    return f'#(.TIMER({matches(TIMERS)}), .SERIAL({matches(SERIAL)}))'


def supports(v, src, dest):
    word = v >> (512 * src)
    if word >> 224 & 1:
        return dest in TIMERS
    # Dedicated serial sites implement two byte-wide pacing intervals.
    return dest in SERIAL and (dest in TIMERS or not (word >> 160 & 0xff00ff00))


def validate(v):
    for c in range(3, 14):
        if not supports(v, c, c):
            raise ValueError(f'unsupported mode or pacing interval at Q{c}')
    return v

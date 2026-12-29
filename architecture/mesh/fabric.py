"""Physical GRID12 topology, configuration offsets and boundary selectors."""

from dataclasses import dataclass

ROWS = ("LTLT", "SLTS", "STLS")
TILES = "".join(ROWS)
COLS = len(ROWS[0])
SITES = range(len(TILES))
ISLAND = tuple(p % COLS // 2 for p in SITES)
STEP = (1, -1, -COLS, COLS)
LANES = (range(3), range(3, 6), range(6, 10), range(10, 14))
SWITCH_BASE = 64 * len(TILES)
SWITCH_BYTES = 7
EVENTS = 42
IO_SITES = (0, 1, 4)
IO_EVENTS = (*range(20, 32), *range(52, 56))


def linked(p, d):
    y, x = divmod(p, COLS)
    return (x < COLS - 1, x > 0, y > 0, y < len(ROWS) - 1)[d]


def forward(d):
    return list(LANES[d]) if d < 2 else [*range(6), *LANES[d]]


@dataclass(frozen=True, order=True)
class Tap:
    site: int
    output: int

    def __post_init__(self):
        if self.site not in SITES or self.output not in range(4):
            raise ValueError("invalid local output")


# Physical selector numbers on each of the four PE-facing track muxes.
CB = ((7, 8, 10, 11), (7, 10, 11, 8),
      (13, 14, 15, 18), (14, 17, 18, 19))


# Inward arrivals at the two SRAM and integrity boundaries.
EDGE = {
    f"{side}.{name}": (base + 3 * b, 3 * b + i)
    for b, side in enumerate(("west", "east"))
    for base, names in (
        (4, ("tx_data", "tx_valid", "rx_room")),
        (8, ("crc_data", "crc_pending", "crc_fault")),
    )
    for i, name in enumerate(names)
}

# External sinks use indices starting at 9, beyond the PE's nine inputs.
# Entries are the ordinary source selectors exposed by each return pool.
RETURNS = {
    4: (*range(14), 16, 17),
    7: (*range(14), 16, 17),
    8: (*range(6), 9, 10, 11, 16),
    11: (*range(9), 16),
}

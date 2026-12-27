"""Decode the external Spatial compiler packet format."""

from itertools import accumulate

from architecture.interconnect.fabric import forward
from architecture.compiler.program import Program

# Input packet addresses only. Placement uses interconnect.fabric.TILES.
NATIVE = "mesh_3x5_edgeio_d_grid15_dual"
LAYOUT = (
    "L0 L1 T5 T4 S10",
    "T8 L2 T3 S9 S13",
    "S6 S7 T12 T11 T14",
)
ROWS, COLS = len(LAYOUT), 5
TILES = tuple(tile for row in LAYOUT for tile in row.split())
OWNER = tuple(int(tile[1:]) for tile in TILES)
POSITION = tuple(OWNER.index(c) for c in range(len(TILES)))
KIND = {"L": "logic", "T": "timer", "S": "shifter"}
KINDS = tuple(KIND[TILES[p][0]] for p in POSITION)
MAIN, AUX = 7, 3
NORTH_TAP = MAIN + COLS - 1

# Direction pairs are opposites. Lane numbers stay fixed across a hop.
STEP = (1, -1, -COLS, COLS)
START = (0, 3, 6, 10, 14)
LANES = tuple(range(a, b) for a, b in zip(START, START[1:]))


def linked(site, direction):
    y, x = divmod(site, COLS)
    return (x < COLS - 1, x > 0, y > 0, y < ROWS - 1)[direction]


def active(site):
    return [s for d, lanes in enumerate(LANES) if linked(site, d) for s in lanes]


def injection_mask(site):
    """Two stored bits per live connection block, zero means through."""
    crc = site in (MAIN, AUX)
    shifter = KINDS[OWNER[site]] == "shifter"
    return sum(
        3 << (2 * s)
        for s in active(site)
        if crc or (shifter and (s < START[2] or (site == NORTH_TAP and s in LANES[2])))
    )


# Two selector nibbles per byte. Each switch starts on a byte boundary.
BASE = tuple(
    accumulate(((len(active(p)) + 1) // 2 for p in range(len(TILES))), initial=1026)
)


def decode(v, interface):
    """Unpack Spatial's interchange format. Physical site numbers end here."""

    def bits(offset, width):
        return (v >> offset) & ((1 << width) - 1)

    def arrival(p, k):
        d = next(i for i, lanes in enumerate(LANES) if k in lanes)
        if not linked(p, d ^ 1):
            if d == 0:
                return (36, 50, 51)[k]
            return 0
        prev = p - STEP[d]
        cell = OWNER[prev]
        if bits(512 * cell, 32) & injection_mask(prev) & (3 << (2 * k)):
            link = bits(512 * cell + 2 * k, 2)
            if link == 1 and prev in (MAIN, AUX):
                return 56 if prev == MAIN else 57
            if prev == MAIN and link == 3 and bits(3408, 16) == 0x42F:
                return 58
            raise ValueError("coded event")
        code = bits(8 * BASE[prev] + 4 * active(prev).index(k), 3 if d < 2 else 4)
        if code in (0, 15):
            return 0
        if code <= 4:
            return (str(cell), code - 1)
        return arrival(prev, forward(d)[code - 5])

    def sink(c, i):
        return source(c, bits(512 * c + 192 + 5 * i, 5))

    def source(c, sel):
        if sel < 2 or sel >= 20:
            return sel
        if sel < 6:
            return (str(c), sel - 2)
        return arrival(POSITION[c], sel - 6)

    def words(c, n):
        return [bits(512 * c + 368 + 16 * j, 16) for j in range(n)]

    if (
        interface.get("contract") != NATIVE
        or interface.get("logic_format") != "lut30-paired-v2"
    ):
        raise ValueError("wrong input ABI")
    pages = [c for i, c in enumerate((6, 7, 9, 10, 13)) if bits(329 * 8 + i, 1)]
    endpoints = [bits(7680 + off, 4) for off in (113, 109, 121, 117)]
    if not bits(7805, 1):
        endpoints[2:] = [15, 15]
    if pages:
        if len(pages) != 2 or endpoints[3] not in pages or endpoints[1] in pages:
            raise ValueError("invalid page assignment")
        pages.remove(endpoints[3])
    sources = {}
    timers = {}
    serial = {}
    logic = {}
    for c, kind in enumerate(KINDS):
        if kind == "logic":
            lut = (
                bits(512 * c + 368, 144)
                | bits(512 * c + 48, 144) << 144
                | bits(512 * c + 312, 56) << 288
            )
            if lut:
                logic[c] = lut
                sources[c] = [sink(c, k) for k in range(8)]
        elif kind == "timer" and any(words(c, 4)):
            timers[c] = words(c, 4)
            sources[c] = [sink(c, i) for i in range(3)]
        elif kind == "shifter" and any(words(c, 7)):
            serial[c] = words(c, 7)
            sources[c] = [sink(c, i) for i in range(6)]
    io = bits(996 * 8, 240)
    pads = []
    for j in range(6):
        off = 80 * (j // 2)
        if io >> (off + 40 + 6 * (j % 2)) & 1:
            for k in range(2):
                pos = off + 52 + 12 * (j % 2) + 6 * k
                sel = (io >> pos) & 63
                if sel >= 2:
                    cell, index = divmod(sel - 2, 4)
                    pads.append((pos, cell, index))

    mode = bits(3408, 16)
    direct = []
    if mode == 0x42F:
        for i in range(4):
            sel = bits(3 * 512 + 64 + 5 * i, 5)
            ref = arrival(NORTH_TAP - COLS, sel + 4) if 2 <= sel < 6 else source(3, sel)
            if not isinstance(ref, tuple):
                raise ValueError("invalid direct CRC source")
            direct.append(ref)

    gate = capture = None
    if bits(7680, 4) == 7:
        gate = source(6, bits(512 * 6 + 64, 5))
        if not isinstance(gate, tuple) or bits(7680 + 105, 4) != 2:
            raise ValueError("unsupported word filter")
        if bits(7807, 1):
            cell, index = divmod(bits(7680 + 117, 6), 4)
            capture = (str(cell), index)
    return Program(
        sources,
        timers,
        serial,
        logic,
        [None if c == 15 else c for c in endpoints],
        pages,
        pads,
        io,
        crc_mode=mode,
        crc_poly=bits(3312, 32),
        crc_residue=bits(3344, 32),
        aux_poly=bits(4 * 512 + 64, 32),
        aux_residue=bits(4 * 512 + 128, 32),
        crc_inputs=tuple(direct),
        flags=bits(1105 * 8, 5),
        match_bytes=bytes((bits(7752, 8), bits(7768, 8))),
        filter_gate=gate,
        filter_capture=capture,
    )

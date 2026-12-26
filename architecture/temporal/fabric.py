"""Physical GRID12 topology, configuration offsets and deterministic event routes."""
from dataclasses import dataclass

ROWS = ('LTSL', 'SFFT', 'TLLS')
TILES = ''.join(ROWS)
COLS = len(ROWS[0])
SITES = range(len(TILES))
ISLAND = tuple(p % COLS // 2 for p in SITES)
STEP = (1, -1, -COLS, COLS)
LANES = (range(3), range(3,6), range(6,10), range(10,14))
SWITCH_BASE = 64 * len(TILES)
SWITCH_BYTES = 7
EVENTS = 42


def linked(p, d):
    y, x = divmod(p, COLS)
    return (x < COLS-1, x > 0, y > 0, y < len(ROWS)-1)[d]


def forward(d):
    return list(LANES[d]) if d < 2 else [*range(6), *LANES[d]]


def hops(src, dst):
    """XY paths keep combinational dependencies acyclic even under bad config."""
    for axis in (0, 2):
        def coord(p):
            return p % COLS if axis == 0 else p // COLS
        d = axis + int((coord(dst) < coord(src)) != (axis == 2))
        while coord(src) != coord(dst):
            yield src, d
            src += STEP[d]


@dataclass(frozen=True, order=True)
class Tap:
    site: int
    output: int

    def __post_init__(self):
        if self.site not in SITES or self.output not in range(4):
            raise ValueError('invalid local output')


class Congestion(ValueError):
    pass


def route(nets):
    """Map (site, sink) -> Tap or constant/external selector. Multicast shares links."""
    tracks, selections = {}, {}
    switches = bytearray(SWITCH_BYTES * len(TILES))
    for (dst, sink), source in sorted(nets.items()):
        if dst not in SITES or sink not in range(8 if TILES[dst]=='L' else 9):
            raise ValueError(f'invalid sink {(dst,sink)}')
        if isinstance(source, int):
            if source not in (0,1) and not 20 <= source < 20+EVENTS:
                raise ValueError(f'invalid external selector {source}')
            selections[dst,sink] = source
            continue
        incoming = None
        for site, d in hops(source.site, dst):
            lanes = LANES[d]
            lane = next((i for i in lanes if tracks.get((site,i)) == source), None)
            if lane is None:
                lane = next((i for i in lanes if (site,i) not in tracks), None)
                if lane is None:
                    raise Congestion(f'link {site} -> {site+STEP[d]} full for {source}')
                tracks[site,lane] = source
                code = 1+source.output if incoming is None else 5+forward(d).index(incoming)
                switches[SWITCH_BYTES*site+lane//2] |= code << (4*(lane%2))
            incoming = lane
        selections[dst,sink] = 2+source.output if incoming is None else 6+incoming
    return switches, selections

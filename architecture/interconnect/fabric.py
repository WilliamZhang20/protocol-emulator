"""Physical GRID12 topology, configuration offsets and deterministic event routes."""

from dataclasses import dataclass
from functools import lru_cache
from itertools import permutations

ROWS = ("LTLS", "SLTF", "FTLS")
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
            raise ValueError("invalid local output")


class Congestion(ValueError):
    pass


# Physical selector numbers on each of the four PE-facing track muxes.
CB = ((7, 8, 10, 11), (7, 10, 11, 8),
      (13, 14, 15, 18), (14, 17, 18, 19))


@lru_cache(None)
def connection_options(site, arrivals):
    """Return all assignments so that a sparse sink can constrain either tap."""
    fixed = (6,9) + ((12,13) if site < 4 else (16,17) if site >= 8 else (12,16))
    options = [(0, {x:10+i for i,x in enumerate(fixed)})]
    arrivals = arrivals.difference(fixed)
    for pair in (0, 2):
        signals = sorted(x for x in arrivals if (x >= 12) == bool(pair))
        choices = []
        for order in permutations((pair, pair+1), len(signals)):
            if all(x in CB[k] for x,k in zip(signals, order)):
                taps = {x:6+k for x,k in zip(signals, order)}
                bits = sum(CB[k].index(x) << (2*k) for x,k in zip(signals, order))
                choices.extend((code | bits, {**pins, **taps}) for code,pins in options)
        options = choices
    return tuple(options)


def connections(site, arrivals):
    options = connection_options(site, arrivals)
    return options[0] if options else None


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


def route(nets, ports=None):
    """Reserve shared tracks for PE sinks, direct DMA and CRC control inputs."""
    tracks, selections, channels = {}, {}, {}
    arrivals = [frozenset() for _ in SITES]
    switches = bytearray(SWITCH_BYTES * len(TILES))

    def write(site, lane, code):
        switches[SWITCH_BYTES * site + lane // 2] |= code << (4 * (lane % 2))

    def connect(dst, path, source, incoming, pool):
        # Commit only after the whole path fits. Failed I/O alternatives
        # must leave both the tracks and the injection channels available.
        pending = {}
        injection = None
        for site, d in path:
            lanes = [k for k in LANES[d] if site + STEP[d] != dst or 6 + k in pool]
            lane = next((k for k in lanes if tracks.get((site, k)) == source), None)
            if lane is None:
                for k in lanes:
                    if (site, k) in tracks:
                        continue
                    if incoming is None and isinstance(source, int):
                        channel = k - LANES[d].start
                        if channel >= 3 or channels.get((site, channel), source) != source:
                            continue
                        injection = site, channel
                        code = 8 if d == 0 else 15
                    elif incoming is None:
                        code = 1 + source.output
                    else:
                        code = 5 + forward(d).index(incoming)
                    lane = k
                    pending[site, k] = code
                    break
                else:
                    return None
            incoming = lane
        selector = 6 + incoming if incoming is not None else 2 + source.output
        if selector not in pool:
            return None
        if injection is not None:
            site, channel = injection
            channels[injection] = source
            write(site, (6 if site == 1 else 3) + channel, IO_EVENTS.index(source))
        for (site, lane), code in pending.items():
            tracks[site, lane] = source
            write(site, lane, code)
        return selector

    requests = []
    for (dst, sink), source in sorted(nets.items()):
        if dst not in SITES or sink not in range(8 if TILES[dst] == "L" else 9):
            raise ValueError(f"invalid sink {(dst, sink)}")
        requests.append(((dst, sink), source))
    for key, source in (ports or {}).items():
        dst, sink = key
        if dst not in RETURNS or sink not in range(9, 12 if dst < 8 else 16):
            raise ValueError(f"invalid edge sink {key}")
        requests.append((key, source))
    # Restricted return pools get first choice of lanes. Route flexible I/O
    # injections last so they can detour around fixed tap and edge paths.
    requests.sort(key=lambda item: (item[1] in IO_EVENTS, item[0][1] < 9))
    for (dst, sink), source in requests:
        pool = RETURNS[dst] if sink >= 9 else range(62)
        if sink < 9 and arrivals[dst]:
            pool = {x for x in range(62) if not 6 <= x < 20 or
                    connections(dst, arrivals[dst] | {x}) is not None}
        if isinstance(source, int):
            if source not in (0, 1) and not 20 <= source <= 58:
                raise ValueError(f"invalid external selector {source}")
            if source not in IO_EVENTS or (dst in IO_SITES and sink < 9):
                if source not in pool:
                    raise ValueError(f"selector {source} unavailable at edge sink")
                selections[dst, sink] = source
                continue
            paths = sorted((list(hops(p, dst)) for p in IO_SITES), key=len)
            paths = [path for path in paths if path and path[0][1] in (0, 3)]
            incoming = None
        else:
            if isinstance(source, Tap):
                start, incoming = source.site, None
            elif isinstance(source, str) and source in EDGE:
                start, incoming = EDGE[source]
            else:
                raise ValueError(f"invalid source {source}")
            paths = [list(hops(start, dst))]
        for path in paths:
            selector = connect(dst, path, source, incoming, pool)
            if selector is not None:
                selections[dst, sink] = selector
                if sink < 9 and 6 <= selector < 20:
                    arrivals[dst] |= {selector}
                break
        else:
            raise Congestion(f"no path for {source} to site {dst} sink {sink}")
    return switches, selections

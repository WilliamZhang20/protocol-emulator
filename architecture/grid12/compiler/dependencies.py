"""Independent checks on actor dependencies and the emitted routing bytes."""
from architecture.grid12.interconnect.fabric import SWITCH_BASE, TILES, Tap


def origin(image, site, selector):
    """Walk the physical encoding backwards without calling the XY router."""
    if selector < 2 or 20 <= selector < 62:
        return selector
    if 2 <= selector < 6:
        return Tap(site, selector-2)
    lane = selector-6
    seen = set()
    while 0 <= lane < 14:
        row, col = divmod(site, 4)
        if lane < 3:
            previous = site-1 if col else None
        elif lane < 6:
            previous = site+1 if col<3 else None
        elif lane < 10:
            previous = site+4 if row<2 else None
        else:
            previous = site-4 if row else None
        if previous is None or (site,lane) in seen:
            break
        seen.add((site,lane))
        site = previous
        code = image[SWITCH_BASE+7*site+lane//2] >> (4*(lane%2)) & 15
        if 1 <= code <= 4:
            return Tap(site,code-1)
        if code < 5 or code > (7 if lane<6 else 14):
            break
        k = code-5
        if lane < 6:
            lane = 3*(lane//3)+k
        else:
            lane = k+4 if lane>=10 and k>=6 else k
    raise ValueError(f'disconnected or cyclic route at site {site}, lane {lane}')


def verify_routes(image, nets):
    for (site, port), expected in nets.items():
        offset = site*64+24
        sel = int.from_bytes(image[offset:offset+7],'little') >> (6*port) & 63
        if origin(image,site,sel) != expected:
            raise ValueError(f'wrong source at site {site} input {port}')


def successors(actor):
    """Reachability over PC transfers. Completion itself needs a service contract."""
    graph = {}
    for s in actor.program:
        options = set()
        if s.pred != 'never':
            options.add(s.yes or s.name)
        if s.pred != 'always':
            options.add(s.no or s.name)
        graph[s.name] = options
    return graph


def check_goal(actor, goal):
    """All paths must hit this instruction given eventual completion at each PC."""
    graph = successors(actor)
    if goal not in graph:
        raise ValueError(f'unknown goal {goal}')
    good = {goal}
    while True:
        more = {k for k,targets in graph.items() if targets <= good} - good
        if not more:
            break
        good |= more
    if actor.program[0].name not in good:
        raise ValueError(f'{actor.name} may livelock before {goal}: {sorted(graph.keys()-good)}')


def check_dependencies(actors):
    """Reject provably unseeded *entry* cycles, not ordinary protocol loops.

    Treat pads, LUT outputs, host parameters and levels as possible seeds.
    After reset a pulse or active output cannot exist before its producer
    launches. An externally reloadable counter is an exception.
    """
    waits = {}
    for a in actors.values():
        if a.role == 'L':
            continue
        names = [name for name,_ in a.events]
        if len(set(names+['always','never'])) != len(names)+2:
            raise ValueError(f'{a.name}: ambiguous event name')
        graph = successors(a)
        reachable = {a.program[0].name}
        while True:
            more = set().union(*(graph[k] for k in reachable)) - reachable
            if not more:
                break
            reachable |= more
        if graph.keys()-reachable:
            raise ValueError(f'{a.name}: unreachable PCs {sorted(graph.keys()-reachable)}')
        entry = a.program[0]
        if entry.op in ('COUNT','STREAK') and entry.param==3:
            continue
        src = dict(a.events).get(entry.start)
        if not isinstance(src,tuple):
            continue
        producer = actors[src[0]]
        if producer.role=='L':
            continue
        output = producer.exports[src[1]]
        # NRZI clear can itself generate pulse1 while aborting an active frame.
        if output.startswith('pulse') or output in ('active','rise','fall'):
            waits[a.name] = producer.name
    for name in waits:
        path = []
        while name in waits:
            if name in path:
                cycle = path[path.index(name):]+[name]
                raise ValueError('unseeded launch cycle: '+' -> '.join(cycle))
            path.append(name)
            name = waits[name]


def check_streams(image, buffers):
    """Bindings and reservations are separate. Validate both before emission."""
    bindings = image[852:856]
    if len(bindings)!=4:
        raise ValueError('missing stream bindings')
    used = set()
    for index, value in enumerate((*bindings, bindings[3] >> 4)):
        if not value & 15:
            continue
        site = (value & 15)-1
        read = index in (0,2)
        if site>=12 or TILES[site] not in 'SF' or site%4//2 != int(index>=2):
            raise ValueError(f'invalid DMA binding at site {site}')
        if (site,read) in used:
            raise ValueError(f'duplicate DMA binding at site {site}')
        used.add((site,read))
    if bindings[3] >> 4 and not bindings[3] & 15:
        raise ValueError('page mode requires two producers')
    ranges = []
    for name, buf in buffers.items():
        lo = buf['base']
        hi = lo+buf['bytes']
        if not 0 <= lo < hi <= 2048:
            raise ValueError(f'out of range {name}')
        for other, start, end in ranges:
            if lo < end and start < hi:
                raise ValueError(f'overlap between {name} and {other}')
            if name.rstrip('2') == other.rstrip('2'):
                if lo//1024 <= (end-1)//1024 and start//1024 <= (hi-1)//1024:
                    raise ValueError(f'contending DMA engines {name} and {other}')
        ranges.append((name,lo,hi))

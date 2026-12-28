"""Independent checks on actor dependencies and the emitted routing bytes."""
from architecture.interconnect.pins import LOGIC, TEMPORAL, service_rows
from architecture.interconnect.fabric import SWITCH_BASE, TILES, Tap


def origin(image, site, selector):
    """Walk the physical encoding backwards without calling the XY router."""
    if (20 <= selector <= 31 or 52 <= selector <= 55) and site not in (0,1,4):
        raise ValueError(f'disconnected I/O selector at site {site}')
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
        if previous is None and site in (4,7,8,11) and lane in range(3*int(col==3),3*int(col==3)+3):
            side = "east" if col else "west"
            names = ("tx_data","tx_valid","rx_room") if row == 1 else ("crc_data","crc_pending","crc_fault")
            return f"{side}.{names[lane%3]}"
        if previous is None or (site,lane) in seen:
            break
        seen.add((site,lane))
        site = previous
        code = image[SWITCH_BASE+7*site+lane//2] >> (4*(lane%2)) & 15
        if site in (0,1,4) and ((lane < 3 and code == 8) or (10 <= lane < 13 and code == 15)):
            field = (6 if site == 1 else 3) + lane % 10
            index = image[SWITCH_BASE+7*site+field//2] >> (4*(field%2)) & 15
            return index+20 if index < 12 else index+40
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


def input_origin(image, site, port):
    offset = site*64+24
    sel = int.from_bytes(image[offset:offset+7],'little') >> (6*port) & 63
    row = (LOGIC if TILES[site] == "L" else TEMPORAL)[port]
    if 12 <= sel < 16:
        base = site*64 + (3 if TILES[site]=="L" else 14)
        gpio = int.from_bytes(image[base:base+2], "little") >> (4*(sel-12)) & 15
        return origin(image,site,gpio+20 if gpio < 12 else gpio+40)
    if sel >= len(row):
        raise ValueError("unconnected PE pin")
    sel = row[sel]
    if sel >= 14:
        base = site*64 + (0 if TILES[site]=="L" else 10)
        event = int.from_bytes(image[base+1:base+3], "little") >> (5*(sel-14)) & 31
        row = service_rows(site, TILES[site]=='L')[sel-14]
        if event >= len(row):
            raise ValueError("reserved service selection")
        sel = row[event]
    elif sel >= 10:
        sel = (6,9,12 if site < 8 else 16,13 if site < 4 else 16 if site < 8 else 17)[sel-10]
    elif sel >= 6:
        base = site*64 + (0 if TILES[site]=='L' else 10)
        code = int.from_bytes(image[base:base+2], 'little')
        # Decode independently of lane assignment and the PEak kernel.
        banks = ((1,2,4,5), (1,4,5,2), (7,8,9,12), (8,11,12,13))
        k = sel-6
        pick = (code >> (2*k)) & 3
        if pick >= len(banks[k]):
            raise ValueError('reserved CB selection')
        sel = 6 + banks[k][pick]
    return origin(image,site,sel)


def verify_routes(image, nets):
    for (site, port), expected in nets.items():
        if input_origin(image,site,port) != expected:
            raise ValueError(f'wrong source at site {site} input {port}')


def verify_ports(image, ports):
    """Decode the packed return pools independently of the router."""
    for (site,port), expected in ports.items():
        if site in (4,7):
            base = 64*(site+4)+54
            pool = (*range(14),16,17)
        else:
            base = 64*site+44
            pool = (*range(6),9,10,11,16) if site==8 else (*range(9),16)
        k = port-9
        code = image[base+k//2] >> (4*(k%2)) & 15
        if code >= len(pool) or origin(image,site,pool[code]) != expected:
            raise ValueError(f'wrong return at site {site} port {port}')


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
        if site>=12 or TILES[site] not in 'SF' or site%4 != (3 if index>=2 else 0):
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

"""GRID12 placement and byte emission for independent local programs."""
from dataclasses import dataclass
from typing import Optional

from architecture.interconnect.fabric import EDGE, IO_EVENTS, IO_SITES, hops, TILES, SITES, ISLAND, SWITCH_BASE, route, Tap, Congestion, connection_options
from architecture.pe.isa import assemble, START, STEP, PRED, WIDTH
from architecture.interconnect.pins import LOGIC, TEMPORAL, service_rows
from architecture.logic.isa import assemble as assemble_logic
from architecture.compiler.dependencies import check_dependencies, check_goal, verify_routes, verify_ports

OUTPUTS = ('zero', 'pulse0', 'pulse1', 'pulse2', 'pulse3', 'level', 'active',
           'near', 'serial', 'bit', 'valid', 'fault', 'pc0', 'pc1', 'rise', 'fall')


@dataclass(frozen=True)
class Actor:
    name: str
    role: str
    program: tuple = ()
    constants: tuple = ()
    # Each event maps a local name to an external selector or (actor, output).
    events: tuple = ()
    clear: object = 0
    data: object = 0
    sample: object = 0
    exports: tuple = ()
    lut: int = 0
    island: Optional[int] = None
    site: Optional[int] = None
    entry_busy: bool = False
    observe_tags: bool = False

    def bindings(self):
        lines = [src for _, src in self.events]
        if self.role == 'L':
            return lines
        return lines + [0]*(6-len(lines)) + [self.clear, self.data, self.sample]

    def fits(self, kind):
        """CLOCK uses the sample input for phase correction only on T."""
        if kind != self.role and not (kind == 'F' and self.role in 'TS'):
            return False
        needs_sync = self.sample != 0 and any(step.op == 'CLOCK' for step in self.program)
        return kind != 'F' or not needs_sync

    def encode(self):
        if (self.entry_busy or self.observe_tags) and self.role != 'F':
            raise ValueError('phase output controls require F')
        image = bytearray(64)
        if self.role == 'L':
            if self.program or self.constants or self.exports or self.clear or self.data or self.sample:
                raise ValueError('logic requires LUT configuration and inputs only')
            if len(self.events)>8 or not 0 <= self.lut < 1<<344:
                raise ValueError('logic configuration overflow')
            bits = self.lut.to_bytes(43, 'little')
            image[46:64], image[6:24], image[39:46] = bits[:18], bits[18:36], bits[36:]
            return image
        if not self.fits(self.role):
            raise ValueError(f'{self.name} needs a dedicated timer for clock correction')
        if (len(self.constants) > 2 and self.constants[2] & 0x6000 == 0x6000
                and any(step.op in ('SHIFT', 'XFER') for step in self.program)):
            raise ValueError(f'{self.name} cannot combine Manchester and NRZI')
        if self.lut or len(self.exports)>4 or len(self.constants)>3:
            raise ValueError('temporal configuration overflow')
        image[:10] = assemble(self.role, [key for key,_ in self.events], self.program)
        for pc, inst in enumerate(self.program):
            if inst.din:
                names = [key for key,_ in self.events[:3]]
                if inst.op not in ('SHIFT', 'XFER') or inst.din not in names:
                    raise ValueError('row DIN requires SHIFT/XFER and one of the first three events')
                image[13] |= (1 + names.index(inst.din)) << (2*pc)
            if inst.op == 'WAIT' or inst.param == 3:
                continue
            if inst.param >= len(self.constants):
                raise ValueError(f'{self.name} missing P{inst.param}')
            arg = self.constants[inst.param]
            if inst.op in ('CLOCK','DELAY','TIMEOUT') and not arg:
                raise ValueError('zero interval')
            if inst.op in ('SHIFT','XFER'):
                if not 1 <= (arg & 31) <= 16:
                    raise ValueError('invalid serial width')
                if arg & 32 and arg>>8 and (len(self.constants)<3 or not self.constants[2]&255):
                    raise ValueError('missing first interval or pace')
        for i, value in enumerate(self.constants):
            if value not in range(65536):
                raise ValueError('operand overflow')
            image[48+2*i:50+2*i] = value.to_bytes(2,'little')
        mux = sum(OUTPUTS.index(name) << (4*i) for i,name in enumerate(self.exports))
        image[31:33] = mux.to_bytes(2,'little')
        return image


def logic(name, inputs, words, upper=0):
    return Actor(name, "L", events=tuple((str(i), pin) for i, pin in enumerate(inputs)),
                 lut=assemble_logic(words, upper_outputs=upper))


def bind_inputs(actor, sources, image, base):
    """Assign physical event pins, then relocate the three operands of every PC."""
    logic = actor.role == 'L'
    rows = LOGIC if logic else TEMPORAL
    gpio = sorted({s for s in sources if s >= 16})
    if len(gpio) > 4:
        return None
    if gpio:
        offset = base + (3 if logic else 14)
        bits = sum((s-16) << (4*i) for i,s in enumerate(gpio))
        image[offset:offset+2] = bits.to_bytes(2,'little')

    def index(k,s):
        if s >= 16:
            return 12 + gpio.index(s)
        return rows[k].index(s) if s in rows[k] else None

    physical = list(range(len(rows)))
    if not logic:
        # Constants use the instruction's built-in never/always codes. The
        # remaining events can move independently of the actor's name order.
        data = {i for i,(key,_) in enumerate(actor.events)
                if any(inst.din == key for inst in actor.program)}
        choices = {i:[k for k in range(3 if i in data else 6)
                      if index(k,s) is not None]
                   for i,s in enumerate(sources[:6]) if s > 1 or i in data}
        order = sorted(choices,key=lambda i:len(choices[i]))
        assigned = {}
        def match(j):
            if j == len(order):
                return True
            i = order[j]
            for k in choices[i]:
                if k in assigned.values():
                    continue
                assigned[i] = k
                if match(j+1):
                    return True
                del assigned[i]
            return False
        if not match(0):
            return None
        physical[:6] = [None]*6
        for i,k in assigned.items():
            physical[k] = i
        relocation = [0,1] + [2+assigned[i] if i in assigned else s
                              for i,s in enumerate(sources[:6])]
        program = int.from_bytes(image[base:base+10], 'little')
        for pc,step in enumerate(actor.program):
            for field in (PRED, STEP, START):
                shift = WIDTH*pc + field.start
                old = (program >> shift) & 7
                program ^= (old ^ relocation[old]) << shift
            if step.din:
                old = (image[base+13] >> (2*pc)) & 3
                image[base+13] ^= (old ^ (assigned[old-1]+1)) << (2*pc)
        image[base:base+10] = program.to_bytes(10,'little')
    codes = [0 if i is None else index(k,sources[i]) for k,i in enumerate(physical)]
    if None in codes:
        return None
    return sum(c << (6*k) for k,c in enumerate(codes)), physical


def compile_array(actors, *, goals=None, islands=None):
    by_name = {a.name:a for a in actors}
    if len(by_name)!=len(actors) or (not actors and not (islands and islands.words)):
        raise ValueError('expected distinct actors')
    cells = {a.name:a.encode() for a in actors}
    choices = {}
    for a in actors:
        choices[a.name] = sorted((p for p in SITES
            if (a.site is None or p==a.site) and (a.island is None or ISLAND[p]==a.island)
            and a.fits(TILES[p])),
            key=lambda p:TILES[p]!=a.role)
    controls = islands.controls if islands else {}
    for bindings in [*(a.bindings() for a in actors), controls.values()]:
        for src in bindings:
            if isinstance(src, str):
                if not islands:
                    raise ValueError(f'disabled edge source {src}')
                islands.validate_source(src)
                continue
            if isinstance(src, int):
                continue
            if not isinstance(src, tuple) or len(src)!=2:
                raise ValueError(f'invalid tap {src}')
            name, index = src
            if name not in by_name or index not in range(4 if by_name[name].role=='L'
                                                        else len(by_name[name].exports)):
                raise ValueError(f'unbound output {src}')
    if islands:
        # Keep the same legal roles and island constraints. Prefer sites close
        # to their attached ports, then fall back if a mesh link fills up.
        for actor in actors:
            origins = [EDGE[v][0] for v in actor.bindings() if isinstance(v,str)]
            targets = [p for (p,_),v in controls.items()
                       if isinstance(v,tuple) and v[0] == actor.name]
            pin_count = sum(v in IO_EVENTS for v in actor.bindings())
            def cost(p):
                distance = sum(len(list(hops(q,p))) for q in origins+targets)
                distance += pin_count * min(len(list(hops(q,p))) for q in IO_SITES)
                return (TILES[p]!=actor.role, distance)
            choices[actor.name].sort(key=cost)
    check_dependencies(by_name)
    for name, goal in (goals or {}).items():
        if name not in by_name or by_name[name].role == 'L':
            raise ValueError(f'no local program for {name}')
        check_goal(by_name[name], goal)
    order = sorted(actors, key=lambda a:(len(choices[a.name]),-len(a.events)))
    assigned = {}

    def solve(i):
        if i < len(order):
            name = order[i].name
            for p in choices[name]:
                if p in assigned.values():
                    continue
                assigned[name] = p
                found = solve(i+1)
                if found is not None:
                    return found
                del assigned[name]
            return None
        def bind(src):
            return Tap(assigned[src[0]],src[1]) if isinstance(src,tuple) else src
        ports = {key:bind(src) for key,src in controls.items()}
        nets = {(assigned[a.name], k):bind(src)
                for a in actors for k,src in enumerate(a.bindings())}
        try:
            switches, selectors = route(nets, ports)
        except Congestion:
            return None
        result = bytearray(SWITCH_BASE) + switches
        physical_nets = {}
        for name, p in assigned.items():
            base = 64*p
            width = 8 if TILES[p]=='L' else 9
            inputs = [selectors.get((p,k),0) for k in range(width)]
            tracks = frozenset(x for x in inputs if 6 <= x < 20)
            services = sorted({x for x in inputs if 32 <= x <= 51 or 56 <= x <= 58})
            if len(services) > 2:
                raise Congestion(f"more than two service events at {name}")
            code = 0
            pins = {x:16+i for i,x in enumerate(IO_EVENTS)}
            banks = service_rows(p, TILES[p]=='L')
            for x in services:
                i = next((k for k,row in enumerate(banks) if x in row), None)
                if i is None or 14+i in pins.values():
                    return None
                pins[x] = 14+i
                code |= banks[i].index(x) << (8+5*i)
            offset = base + (0 if TILES[p]=='L' else 10)
            options = connection_options(p, tracks)
            for cb, taps in (options if retry else options[:1]):
                result[base:base+64] = cells[name]
                result[offset:offset+3] = (code | cb).to_bytes(3, 'little')
                sources = [taps.get(x, pins.get(x,x)) for x in inputs]
                routed = bind_inputs(by_name[name], sources, result, base)
                if routed is not None:
                    break
            else:
                return None
            sel, physical = routed
            for k,i in enumerate(physical):
                if i is not None and (p,i) in nets:
                    physical_nets[p,k] = nets[p,i]
            if TILES[p] == 'F':
                actor = by_name[name]
                sel |= actor.entry_busy << 54 | actor.observe_tags << 55
            result[base+24:base+24+(width*6+7)//8] = sel.to_bytes((width*6+7)//8,'little')
        if islands:
            islands.emit(result, selectors)
            verify_ports(result, ports)
        verify_routes(result, physical_nets)
        return bytes(result), dict(assigned)

    # Keep the first deterministic placement when possible. Retry with all
    # tap permutations only when the canonical wiring could not place the graph.
    for retry in (False, True):
        found = solve(0)
        if found is not None:
            return found
    raise Congestion('no legal placement and XY routes')

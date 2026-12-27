"""GRID12 placement and byte emission for independent local programs."""
from dataclasses import dataclass
from typing import Optional

from architecture.grid12.interconnect.fabric import TILES, SITES, ISLAND, SWITCH_BASE, route, Tap, Congestion
from architecture.grid12.pe.isa import assemble
from architecture.grid12.compiler.dependencies import check_dependencies, check_goal, verify_routes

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
        for inst in self.program:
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


def compile_array(actors, *, goals=None):
    by_name = {a.name:a for a in actors}
    if len(by_name)!=len(actors) or not actors:
        raise ValueError('expected distinct actors')
    cells = {a.name:a.encode() for a in actors}
    choices = {}
    for a in actors:
        choices[a.name] = sorted((p for p in SITES
            if (a.site is None or p==a.site) and (a.island is None or ISLAND[p]==a.island)
            and a.fits(TILES[p])),
            key=lambda p:TILES[p]!=a.role)
        for src in a.bindings():
            if isinstance(src, int):
                continue
            name, index = src
            if name not in by_name or index not in range(4 if by_name[name].role=='L'
                                                        else len(by_name[name].exports)):
                raise ValueError(f'unbound output {src}')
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
        nets = {(assigned[a.name], k):src if isinstance(src,int) else Tap(assigned[src[0]],src[1])
                for a in actors for k,src in enumerate(a.bindings())}
        try:
            switches, selectors = route(nets)
        except Congestion:
            return None
        result = bytearray(SWITCH_BASE) + switches
        for name, p in assigned.items():
            base = 64*p
            result[base:base+64] = cells[name]
            width = 8 if TILES[p]=='L' else 9
            sel = sum(selectors.get((p,k),0) << (6*k) for k in range(width))
            if TILES[p] == 'F':
                actor = by_name[name]
                sel |= actor.entry_busy << 54 | actor.observe_tags << 55
            result[base+24:base+24+(width*6+7)//8] = sel.to_bytes((width*6+7)//8,'little')
        verify_routes(result, nets)
        return bytes(result), dict(assigned)

    found = solve(0)
    if found is None:
        raise Congestion('no legal placement and XY routes')
    return found

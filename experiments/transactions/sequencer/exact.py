"""Exact fallback for congested GRID15 routes on the acyclic track graph."""
import re
import subprocess

from routing import (forward, LAYOUT, OFFSETS, OWNER, PORTS, POSITION, STEP,
                     TRACKS, active, audit, endpoint, injection_mask, injections, put)


class NoRoute(ValueError):
    """This placement cannot route with the available switch tracks."""


def alternatives(src, target, kind):
    def extend(p, slot, path):
        if p == target:
            if slot is not None:
                yield slot+(2 if kind=='return' else 6), path
            elif kind != 'return':
                yield (src-2)%4+2, path
        for k in active(p):
            if slot is None:
                if isinstance(src, tuple):
                    if not (injection_mask(p) >> (2*k) & 3):
                        continue
                    code = -src[2]
                else:
                    code = (src-2)%4+1
            elif slot in forward(p,k):
                code = 5+forward(p,k).index(slot)
            else:
                continue
            yield from extend(p+STEP[PORTS[k]], k, path+[(p,k,code)])
    if isinstance(src,int):
        yield from extend(POSITION[(src-2)//4],None,[])
    elif src[0] == 'stream':
        for row in range(3):
            yield from extend(5*row,src[1],[])
    else:
        yield from extend(POSITION[src[1]],None,[])


def solve(v, requests, *, timeout=10):
    # Each sink chooses one path. Sharing is legal iff each shared track
    # selects the same predecessor, all the way back to the driver.
    clauses = ['(set-logic QF_BV)']
    for p,k in OFFSETS:
        clauses.append(f'(declare-const a{p}_{k} (_ BitVec 5))')
    options = []
    for off, src in requests.items():
        terms = []
        for sel, path in alternatives(src,*endpoint(off)):
            name = f'b{len(options)}'
            options.append((off,sel,path))
            terms.append(name)
            clauses.append(f'(declare-const {name} Bool)')
            for p,k,code in path:
                clauses.append(f'(assert (=> {name} (= a{p}_{k} (_ bv{code%32} 5))))')
        if not terms:
            raise NoRoute(('unreachable',src,off))
        clauses.append('(assert (or '+' '.join(terms)+'))')
    clauses.extend(['(check-sat)', '(get-model)'])
    result = subprocess.run(['z3','-in'], text=True, input='\n'.join(clauses),
                            capture_output=True, timeout=timeout)
    if result.stdout.startswith('unsat'):
        raise NoRoute('incompatible track assignments')
    if result.returncode or not result.stdout.startswith('sat'):
        raise ValueError(result.stdout[:100])
    image = v & ~TRACKS
    for p,c in enumerate(OWNER):
        image &= ~(injection_mask(p) << (512*c))
    chosen = set()
    for match in re.findall(r'define-fun b(\d+) \(\) Bool\s+true',result.stdout):
        off,sel,path = options[int(match)]
        chosen.add(off)
        image = put(image,off,4 if endpoint(off)[1]=='return' else 5,sel)
        for p,k,code in path:
            if code < 0:
                image = put(image,512*LAYOUT[p]+2*k,2,-code)
            else:
                image = put(image,OFFSETS[p,k],4,code)
    if chosen != set(requests):
        raise ValueError('incomplete route')
    audit(image,requests,injections(image))
    return image

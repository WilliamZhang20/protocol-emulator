"""Inductive parallel progress on a fixed twelve-site production array."""
import argparse
import tempfile

import z3 as z

from architecture.mesh.fabric import TILES
from architecture.verification.formal.array_model import FrozenArray
from architecture.verification.formal.prove_state import prove
from architecture.verification.formal.prove_memory import relation
from architecture.verification.lut_vectors import encode


# Independent specification at the array event port, after host and DMA logic.
REQUEST = {1: 16, 3: 17, 4: 20, 6: 21, 7: 23, 8: 22, 9: 24, 11: 25}
LOGIC = [p for p, kind in enumerate(TILES) if kind == 'L']


def image():
    data = bytearray(896)
    toggle = encode(0x0f0f, pins=('in1', 'in2', 'q0', 'in0'))
    for site in LOGIC:
        base = 64 * site + 46
        data[base:base+4] = toggle.to_bytes(4, 'little')
    # WAIT on event 0. Both branches advance and each row emits its own tag.
    rows = 0
    for pc in range(4):
        dest = (pc + 1) % 4
        word = (2 << 14) | (dest << 6) | (dest << 4) | pc
        rows |= word << (20 * pc)
    for island in ((1, 4, 8, 9), (3, 6, 7, 11)):
        for selector, site in enumerate(island, start=2):
            base = 64 * site
            data[base:base+10] = rows.to_bytes(10, 'little')
            data[base+11] = selector
            data[base+24] = 3  # first service mux to event 0
            data[base+31:base+33] = b'\x21\x43'  # expose all four pulse bits
    return data


def register(site):
    block = 'paired.tile.core.q' if site in LOGIC else 'programmable.tile.core.pc'
    return f'cell_block[{site}].{block}'


def taps(r, t, site):
    return z.Extract(4*site + 3, 4*site, r.wire(t, 'taps'))


def request(r, t, site):
    k = REQUEST[site]
    return z.Extract(k, k, r.wire(t, 'events')) == 1


def local_step(r, t, site):
    current = r.wire(t, register(site))
    nxt = r.wire(t+1, register(site))
    out = taps(r, t+1, site)
    if site in LOGIC:
        toggle = ~z.Extract(0, 0, current)
        return z.And(nxt == z.ZeroExt(7, toggle), out == z.ZeroExt(3, toggle))
    go = request(r, t, site)
    tag = z.BitVecVal(1, 4) << z.ZeroExt(2, current)
    return z.And(nxt == z.If(go, current + 1, current), out == z.If(go, tag, 0))


def check(r):
    s = z.Solver()
    s.add(r.step(0))
    running = z.And(r.wire(0, 'rst_n'), r.wire(0, 'run'))
    initial, step = [], []
    for p in range(len(TILES)):
        initial.extend([r.wire(1, register(p)) == 0, taps(r, 1, p) == 0])
        step.append(local_step(r, 0, p))
    prove(s, z.Not(running), z.And(*initial), 'reset or stop initializes every site')
    prove(s, running, z.And(*step), 'simultaneous product of independent local transitions')

    # A concrete reachable cover checks the four-row wrap under maximum overlap.
    s = z.Solver()
    s.add(r.step(0), z.Not(r.wire(0, 'rst_n')))
    trace = []
    for t in range(1, 5):
        s.add(r.step(t), r.wire(t, 'rst_n'), r.wire(t, 'run'))
        for p in REQUEST:
            s.add(request(r, t, p))
            trace.extend([taps(r, t+1, p) == 1 << (t-1), r.wire(t+1, register(p)) == t % 4])
        for p in LOGIC:
            trace.append(taps(r, t+1, p) == t % 2)
    prove(s, True, z.And(*trace), 'all sites advance on four consecutive edges')


def crossed_request(r):
    # Site 1 now listens to site 4. A single request must expose the extra advance.
    s = z.Solver()
    s.add(r.step(0), z.Not(r.wire(0, 'rst_n')), r.step(1), r.wire(1, 'rst_n'), r.wire(1, 'run'))
    for p in REQUEST:
        s.add(request(r, 1, p) == (p == 4))
    prove(s, True, z.And(z.Not(local_step(r, 1, 1)), taps(r, 2, 1) == 1,
                         *[local_step(r, 1, p) for p in range(len(TILES)) if p != 1]), 'crossed selector causes a false launch')


def banks(yosys):
    """Each bank can grant independently, even if the other bank is busy."""
    m = relation(yosys)

    def bank(t, b, name):
        return m.wire(t, f'island[{b}].bank.{name}')

    s = z.Solver()
    s.add(m.wire(0, 'rst_n'))
    for b in range(2):
        req = bank(0, b, 'req')
        grant = bank(0, b, 'ready')
        prove(s, True, z.And((grant & ~req) == 0, (grant & (grant - 1)) == 0,
                             (grant != 0) == (req != 0)), f'bank {b} exclusive service')
        for client in (1, 2, 4):
            prove(s, req == client, grant == client, f'bank {b} uncontested client {client}')

    # Start two four-byte readers together from reset. Buffer capacity
    # admits two consecutive reads before either consumer has to drain.
    for same in (False, True):
        s = z.Solver()
        for t in range(5):
            def w(name):
                return m.wire(t, name)
            s.add(m.step(t), w('rst_n') == (t > 0), w('rd_start') == (3 if t == 1 else 0),
                  w('rd_length') == (4 << 11 | 4), w('rd_base') == ((16 if same else 1024) << 11),
                  w('wr_start') == 0, z.Not(w('host_req')), z.Not(w('page_valid')))
        grants = [bank(t, b, 'ready') == (0 if same and b == 1 else 2)
                  for t in (3, 4) for b in range(2)]
        prove(s, True, z.And(*grants), 'one shared bank versus two independent banks')
    print('PASS exclusive bank grants, simultaneous reads and same-bank serialization')


def main(yosys):
    banks(yosys)
    assert set(REQUEST) == {p for p, kind in enumerate(TILES) if kind in 'TS'}
    assert len(set(REQUEST.values())) == 8 and len(LOGIC) == 4
    signals = ['run', 'rst_n', 'events', 'taps'] + [register(p) for p in range(len(TILES))]
    with tempfile.TemporaryDirectory() as wd:
        array = FrozenArray(yosys, wd)
        data = image()
        check(array.specialize(data, signals))
        data[64 + 11] = data[4*64 + 11]
        crossed_request(array.specialize(data, signals))
    print('PASS 12-site product, 256 request masks, four-row wrap and crossed-service control')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--yosys', default='yosys')
    main(parser.parse_args().yosys)

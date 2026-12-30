"""Inductive refill obligations on the flattened production host."""
import z3 as z
from peak import family
from pysmt.shortcuts import Solver

from architecture.programming.links import inject, row_hop, row_return, row_tap
from architecture.sequencer.paging import page_fence, fetch_guard

from architecture.verification.formal.prove_state import prove


def signals():
    common = ('running page_link page_status reg_a write_bank waiting grant turn request '
              'pick_east mem_rvalid mem_rdata c_data code_req mem_req mem_wait mem_ready mem_we '
              'mem_addr mem_wdata owed ctl_wr cfg_busy command pend').split()
    return common + [f'playback[{bank}].{name}' for bank in range(2)
                     for name in 'index site armed fault filling pipe'.split()]


def check_host(rel, solver):
    def wire(name, edge=0):
        return rel.wire(edge, name)

    def bit(word, k):
        return z.Extract(k, k, word) == 1

    reset = z.Not(wire('rst_n'))
    waiting = wire('waiting')
    prove(solver, reset, wire('waiting', 1) == 0, 'abort outstanding reads on reset')
    prove(solver, waiting != 3, wire('waiting', 1) != 3, 'one outstanding SRAM read')
    code, user, owed = wire('code_req'), wire('mem_req'), wire('owed')
    blocked = z.Or(waiting != 0, wire('mem_wait'), wire('cfg_busy'), wire('ctl_wr'),
                   wire('command'), wire('pend'))
    demand = wire('request') != 0
    eligible = z.And(z.Not(reset), demand, z.Not(blocked))
    prove(solver, reset, z.Not(wire('owed', 1)), 'reset host priority')
    prove(solver, blocked, z.Not(code), 'preserve outstanding read and control ordering')
    prove(solver, eligible, code == z.Or(owed, z.Not(user)), 'contested service order')
    prove(solver, z.And(eligible, user, z.Not(owed), wire('mem_ready')),
          wire('owed', 1), 'host service reserves next refill')
    prove(solver, z.And(z.Not(reset), demand, owed, z.Not(wire('grant'))),
          wire('owed', 1), 'reservation survives backpressure')
    prove(solver, wire('grant'), z.Not(wire('owed', 1)), 'restore host priority')
    prove(solver, z.And(z.Not(reset), user, z.Or(code, waiting != 0)),
          z.And(wire('mem_req', 1), *[wire(k, 1) == wire(k)
                for k in ('mem_we', 'mem_addr', 'mem_wdata')]), 'retain preempted host transaction')
    prove(solver, z.And(wire('request') == 3, wire('grant')),
          z.And(wire('pick_east') == wire('turn'), wire('turn', 1) != wire('turn')),
          'alternate on accepted contested reads')
    prove(solver, reset, z.Not(wire('running', 1)), 'reset stops host')
    for bank in range(2):
        def local(name, edge=0):
            return wire(f'playback[{bank}].{name}', edge)

        idx, nxt = local('index'), local('index', 1)
        link = z.Extract(16*bank+15, 16*bank, wire('page_link'))
        status = z.Extract(4*bank+3, 4*bank, wire('page_status'))
        send, addr = bit(link, 15), z.Extract(11, 8, link)
        write = bit(wire('write_bank'), bank)
        select = z.And(write, wire('reg_a') == 0x60)
        stop = z.Or(reset, z.Not(wire('running')), select)
        valid = z.ULE(idx, 4)
        prove(solver, stop, z.And(z.Not(send), nxt == 0), 'restart at byte zero')
        prove(solver, valid, z.And(z.ULE(nxt, 4),
              nxt == z.If(z.Or(stop, z.And(send, idx == 4)), z.BitVecVal(0, 3),
                          z.If(send, idx + 1, idx))), 'consecutive five-byte epochs')
        prove(solver, z.Not(select), z.Or(reset, local('site', 1) == local('site')),
              'site stable until abort')
        site = local('site')
        dest = z.Concat(z.Extract(3, 2, site), z.Extract(0, 0, site))
        expected = z.ZeroExt(1, idx) + z.If(bit(status, 1), z.BitVecVal(0, 4), z.BitVecVal(5, 4))
        prove(solver, z.And(valid, send),
              z.And(local('armed'), z.Not(local('fault')), bit(status, 0),
                    z.Not(bit(status, 2)), z.Extract(14, 12, link) == dest,
                    addr == expected, z.Or(addr == 4, addr == 9) == (idx == 4),
                    z.Extract(1, 0, local('pipe', 1)) == 3),
              'inactive half and publication against returned status')
        prove(solver, z.And(valid, send, z.Not(local('filling'))),
              z.And(write, wire('reg_a') == 0x61 + z.ZeroExt(5, idx),
                    z.Extract(7, 0, link) == wire('c_data')), 'ordered host bytes')
        prove(solver, z.And(valid, send, local('filling')),
              z.And(bit(waiting, bank), wire('mem_rvalid'),
                    z.Extract(7, 0, link) == wire('mem_rdata'),
                    z.Implies(idx == 4, z.Extract(4, 2, local('pipe', 1)) == 6)),
              'SRAM response belongs to requesting cursor')
        pending = bit(waiting, bank)
        quiet = z.Or(local('pipe') == 0, z.Not(pending))
        prove(solver, z.Not(wire('running')), z.And(local('pipe', 1) == 0, nxt == 0),
              'stopped host clears delivery guard')
        prove(solver, quiet, z.Or(local('pipe', 1) == 0,
              z.Not(bit(wire('waiting', 1), bank))), 'no response in flight during guard')
        stage = z.Extract(1, 0, local('pipe'))
        prove(solver, z.And(quiet, stage != 0, wire('running')),
              z.And(z.Not(send), z.Extract(1, 0, local('pipe', 1)) == stage - 1),
              'three quiet cycles after every launch')
        drain = z.Extract(4, 2, local('pipe'))
        prove(solver, z.And(quiet, drain != 0, wire('running')),
              z.And(z.Not(z.And(send, local('filling'))),
                    z.Extract(4, 2, local('pipe', 1)) == drain - 1),
              'six quiet SRAM cycles after last byte')
        prove(solver, local('pipe') != 0, z.Not(bit(wire('request'), bank)),
              'delivery and status guards block SRAM reissue')
    print('PASS host RTL byte order, abort, publication offsets, guards and shared SRAM grants')


def check_delivery():
    """One live packet followed by three quiet cycles, starting with empty links."""
    f = family.SMTFamily()
    bit, bv = f.Bit, f.BitVector
    send, hop, tap, fence, fetch = (block(f)() for block in
                                   (inject, row_hop, row_tap, page_fence, fetch_guard))
    link = bv[16](name='link')
    east, owner, half = (bit(name=name) for name in ('east', 'owner', 'half'))
    raw = bv[20](name='raw')
    with Solver(name='z3') as bridge:
        def expr(v):
            return bridge.converter.convert(v.value)

        solver = z.Solver()
        site, offset = expr(link[12:15]), expr(link[8:12])
        solver.add(expr(link[15]), z.ULT(site, 6), z.ULT(offset, 10),
                   z.ULT(offset, 5) == expr(owner))
        held = [bv[18](name=f'old_{r}').concat(bv[1](0)) for r in range(3)]
        obligations = []
        for tick in range(4):
            packet = send(east, bit(0), bv[11](0), bv[8](0), link if tick == 0 else bv[16](0))
            for row in range(3):
                old = held[row]
                result = hop(bit(1), bv[2](row), packet, old)
                held[row] = result[:19]
                packet = old[:18].concat(bv[1]([result[19]]))
                for side in range(2):
                    out = tap(bv[2](row), bit(side), held[row][:18], result[20])
                    hit = z.And(site == 2*row+side, tick == row+1)
                    obligations.append(expr(out[14]) == hit)
                    if tick != row+1:
                        continue
                    pins = fence(bit(1), bit(1), half, owner, bit(0), out[14], out[8:12])
                    parked = expr(half) != expr(owner)
                    obligations.append(z.Implies(hit, z.And(
                        expr(out[:14]) == z.ZeroExt(2, expr(link[:12])),
                        expr(pins[2]), expr(pins[0]) == expr(owner),
                        expr(pins[1]) == z.Or(offset == 4, offset == 9),
                        expr(pins[6]) == parked,
                        expr(fetch(pins[6], raw)) == z.If(parked, 0, expr(raw)))))
        obligations.extend(z.Not(expr(v[18])) for v in held)
        # Hold the selection for two return edges. Other sites may change.
        reply = row_return(f)()
        upstream = [bv[4](name=f'up_{i}') for i in range(2)]
        samples = []
        for tick in range(3):
            status = [bv[4](name=f's_{tick}_{i}') for i in range(6)]
            samples.append(status)
            below = upstream + [bv[4](0)]
            replies = [reply(bv[2](r), link[12:15], status[2*r], status[2*r+1], below[r])
                       for r in range(3)]
            upstream = replies[1:]
        for target in range(6):
            expected = samples[2-target//2][target]
            prove(solver, site == target, expr(replies[0]) == expr(expected),
                  f'status latency {target}')
            prove(solver, site == target, z.And(*obligations), f'row delivery {target}')
    print('PASS PEak live routing, exact strobe, status latency, publication and parked fetch')

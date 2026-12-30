"""Independent checks of the refill protocol, including the byte/half boundary."""
from itertools import product
from peak import family
from architecture.programming.links import inject, row_hop, row_tap, row_return, switch_tap
from architecture.io.command import param_stage
from architecture.programming.refill import (delivery, page_address, page_range, page_request,
                                             page_session, page_writer, refill_port)
from architecture.sequencer.paging import page_fence, fetch_guard


def call(model):
    cls = model(family.PyFamily())
    kinds = cls.input_t.field_dict
    step = cls()

    def invoke(*args):
        assert len(args) == len(kinds)
        return int(step(*(t(v) for t, v in zip(kinds.values(), args))))
    return invoke


def check():
    fence, fetch = call(page_fence), call(fetch_guard)
    for run, mode, pc, owner, full, pulse in product(range(2), repeat=6):
        for offset in range(16):
            word = fence(run, mode, pc, owner, full, pulse, offset)
            live = run and mode
            accept = live and pulse and not full and offset//5 == 1-owner
            swap = live and full and pc != owner
            assert (word >> 2 & 1) == accept
            assert (word & 1) == (live and (pc if swap else owner))
            assert (word >> 1 & 1) == (live and not swap and (full or (accept and offset%5 == 4)))
            blocked = live and pc != owner and not full
            assert word >> 6 == blocked
            assert fetch(blocked, 0xfffff) == (0 if blocked else 0xfffff)

    check_links()
    check_guards()
    check_delivery_timing()
    check_port()
    check_ranges()
    check_writer()
    check_session()


def check_links():
    send, hop, tap, switch, reply = map(call, (inject, row_hop, row_tap, switch_tap, row_return))
    for address in range(896):
        data = address * 73 & 255
        written = []
        for bank in range(2):
            packet = send(bank, 1, address, data, 0)
            for row in range(3):
                state = hop(1, row, packet, 0) & 0x7ffff
                control = hop(1, row, 0, state)
                fire = control >> 20
                payload = state & 0x3ffff
                packet = payload | ((control >> 19 & 1) << 18)
                if not fire:
                    continue
                pair = 2*row + bank
                route = switch(payload, fire)
                if route >> 15:
                    offset = route >> 8 & 127
                    assert offset // 14 == pair
                    written.append((768+offset, route & 255))
                for side in range(2):
                    pe = tap(row, side, payload, fire)
                    if pe >> 14:
                        written.append((128*pair+64*side+(pe >> 8 & 63), pe & 255))
        assert written == ([(address, data)] if address < 852 else []), address

    for bank, site, offset in product(range(2), range(6), range(10)):
        packet = send(bank, 0, 0, 0, 0x8000 | site << 12 | offset << 8 | 0xa5)
        assert packet == 1 << 18 | site << 14 | offset << 8 | 0xa5
        assert switch(packet & 0x3ffff, 1) == 0
        status = 0
        for row in reversed(range(3)):
            status = reply(row, site, 2*row+1, 2*row+2, status)
        assert status == site+1

    stage = call(param_stage)
    for bank, target, commit in product(range(2), repeat=3):
        assert stage(1, bank, target, commit, 0xabcd, 123) == (
            0xabcd if bank == target and commit else 123)


def check_guards():
    """Compare all states, even overlapping writes, to independent event histories."""
    interlock = call(delivery)

    def encode(history):
        def remaining(bits, length):
            return next((length-i for i in range(length) if bits & (1 << i)), 0)
        return remaining(history, 3) | remaining(history >> 3, 6) << 2

    for history in range(512):
        active = int(bool(history & 7)) | int(bool(history >> 3)) << 1
        for run, store, final in product(range(2), repeat=3):
            shifted = (history << 1) & 0x1f6
            expected = (shifted | store | (store & final) << 3) if run else 0
            out = interlock(run, store, final, encode(history))
            assert out >> 5 == active and out & 31 == encode(expected)
    # The only unused drain count, 7, also recovers or restarts in one edge.
    for stage, run, store, final in product(range(4), range(2), range(2), range(2)):
        out = interlock(run, store, final, 28 | stage)
        assert out >> 5 == (2 | int(stage != 0))
        assert out >> 2 & 7 == (6 if run else 0)


def check_delivery_timing():
    """Check both islands on the same edges, including bottom-to-top changes."""
    send, hop, tap = map(call, (inject, row_hop, row_tap))
    held = [[0]*3 for _ in range(2)]
    due = {}
    for tick in range(100):
        observed = []
        for bank in range(2):
            packet = 0
            if tick < 96 and tick % 4 == 0:
                site = (5-tick//4+bank) % 6
                offset, data = (tick//4) % 10, tick+bank
                link = 0x8000 | site << 12 | offset << 8 | data
                packet = send(bank, 0, 0, 0, link)
                due.setdefault(tick+site//2+1, []).append((bank, site, offset, data))
            for row, old in enumerate(held[bank]):
                control = hop(1, row, packet, old)
                held[bank][row] = control & 0x7ffff
                packet = (old & 0x3ffff) | ((control >> 19 & 1) << 18)
                for side in range(2):
                    result = tap(row, side, held[bank][row] & 0x3ffff, control >> 20)
                    if result >> 14:
                        observed.append((bank, 2*row+side, result >> 8 & 63, result & 255))
        assert observed == due.pop(tick, []), (tick, observed)
    assert not due


def check_port():
    f = family.PyFamily()
    Port = refill_port(f)

    def port(reset, write, offset, east, focus, turn, west, right, wait, user, busy, ready, owed=0):
        unit = Port(f.BitVector[3](focus | turn << 1 | owed << 2))
        args = (reset, write, offset, east, west, right, wait, user, busy, ready)
        pins = unit(*(kind(arg) for kind, arg in zip(Port.input_t.field_dict.values(), args)))
        return int(unit.state) | int(pins) << 3

    for turn, west, east, waiting, user, busy, ready, write, owed in product(range(2), repeat=9):
        out = port(1,write,0x61,0,0,turn,west,east,waiting,user,busy,ready,owed)
        demand = west or east
        issue = demand and not (waiting or (user and not owed) or busy or write)
        bank = east and (turn or not west)
        assert out >> 5 & 1 == issue
        assert out >> 6 & 1 == bank
        assert out >> 7 == (issue and ready)
        assert out >> 1 & 1 == (1-bank if issue and ready else turn)
        assert out >> 2 & 1 == (demand and not (issue and ready) and
                               (owed or (user and ready and not waiting)))
    for focus, bank, offset in product(range(2),range(2),(0x60,0x61,0x69)):
        out = port(1,1,offset,bank,focus,0,1,1,0,0,0,1)
        target = focus if offset == 0x61 else bank
        assert out & 1 == target
        assert out >> 3 & 3 == (0 if offset == 0x69 else 1 << target)


def check_ranges():
    reader, address, cursor = call(page_request), call(page_address), call(page_range)
    for run, enabled, full, active in product(range(2), repeat=4):
        assert reader(run, enabled, full, active) == (run and enabled and not full and active)
    for bank, dense in product(range(2), repeat=2):
        slots = range(204) if dense else range(bank*128,bank*128+128)
        for slot in slots:
            for i in range(5):
                addr = 1024*bank + 4 + slot*5 if dense else slot*8
                fields = slot | i << 8 | dense << 11 | bank << 12
                other = fields ^ 0x1fff
                west, east = (other, fields) if bank else (fields, other)
                assert address(bank, west, east) == addr + i
        for base in (0,1,126,127,128,129,202,203,204,255):
            for end in range(256):
                state = cursor(0,1,0x6a if dense else 0x67,end,bank,1,0,
                               base,0,base,0,0,0,1,0)
                legal = base in slots and end in slots and base <= end
                assert state >> 43 & 3 == (1 if legal else 2)
    for first, stop, end, repeat in product((0,3),range(8),range(8),range(3)):
        state = cursor(0,1,0x6a,end,0,1,0,first,0,first,stop,repeat,0,1,1)
        legal = first <= end and (not repeat or first <= stop <= end and (stop-first)%2)
        assert state >> 43 & 3 == (1 if legal else 2)
        if not legal:
            continue
        expected = list(range(first,stop+1))*repeat + list(range(first,end+1))
        for i, slot in enumerate(expected):
            assert state & 255 == slot
            state = cursor(0,0,0,0,0,0,1,slot,end,first,stop,state>>32&255,1,1,1)
            assert state >> 45 == (i == len(expected)-1)


def check_writer():
    writer = call(page_writer)
    for site in (1,3,4,6,7,8,9,11):
        for owner, full, auto in product(range(2), repeat=3):
            for k, byte in product(range(5), repeat=2):
                state = 1 + 2*owner + 4*full
                value = writer(1,1,not auto,0x61+byte,0xad,state,site,k,
                               auto,auto,0,1,0,1,0xca,0,0,0)
                accept = not full and (auto or byte == k)
                assert value >> 38 & 1 == accept
                if accept:
                    assert value >> 30 & 255 == (0xca if auto else 0xad)
                    assert value >> 19 & 2047 == 1024 + 64*site + 5*(1-owner) + k
                    assert value >> 4 & 7 == (k+1)%5

    for response in (0,1):
        abort = writer(1,1,1,0x60,4,1,1,4,1,1,0,1,0,response,99,0,0,0)
        assert abort >> 38 & 1 == 0 and abort & 0x7ff == (4 | 1024 | (1-response)<<8)


def check_session():
    session = call(page_session)
    assert session(1,0,1,0,1,0,0) == 1
    assert session(1,0,0,0,0,1,0) == 3
    assert session(1,0,1,0,0,1,1) == 3
    assert session(1,1,0,1,0,1,1) == 0
    print('PASS row delivery, parameter commits, page ownership, branch fences, local SRAM ranges and restart')


if __name__ == '__main__':
    check()

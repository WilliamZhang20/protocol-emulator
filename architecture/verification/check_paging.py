"""Independent checks of the refill protocol, including the byte/half boundary."""
from itertools import product
from peak import family
from architecture.host.refill import page_writer, page_request, page_session
from architecture.pe.paging import page_fence, fetch_guard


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

    request, writer = call(page_request), call(page_writer)
    for pending, user, busy, full, auto in product(range(2), repeat=5):
        for slot in (0,127,128,255):
            for k in range(5):
                result = request(1,1,full,auto,pending,user,busy,slot,k)
                assert result & 2047 == 8*slot+k
                assert result >> 11 == (auto and not (pending or user or busy or full))
    for site in (1,3,4,6,7,8,9,11):
        for owner, full, auto in product(range(2), repeat=3):
            for k, byte in product(range(5), repeat=2):
                state = 1 + 2*owner + 4*full
                value = writer(1,1,not auto,0x61+byte,0xad,state,site,k,3,4,
                               auto,auto,0,1,0,1,0xca)
                accept = not full and (auto or byte == k)
                assert value >> 54 == accept
                if accept:
                    assert value >> 46 & 255 == (0xca if auto else 0xad)
                    assert value >> 35 & 2047 == 1024 + 64*site + 5*(1-owner) + k
                    assert value >> 4 & 7 == (k+1)%5
        for slot in (0,1,126,127,128,129,254,255):
            for end in range(256):
                value = writer(1,1,1,0x67,end,1,site,0,slot,0,0,0,0,1,0,0,0)
                assert value >> 23 & 1 == (slot <= end and slot//128 == end//128 == site%4//2)
    session = call(page_session)
    assert session(1,0,1,0,1,0,0) == 1
    assert session(1,0,0,0,0,1,0) == 3
    assert session(1,0,1,0,0,1,1) == 3
    assert session(1,1,0,1,0,1,1) == 0
    print('PASS page ownership, store addresses, branch fences, local SRAM ranges and restart')


if __name__ == '__main__':
    check()

"""Multi-edge checks on persistent PEak controllers, without proof adapters."""
from peak import family

from architecture.io.link import BOX, LINK, host_link, stream_descriptor
from architecture.programming.refill import (page_cursor, refill_port, refill_session,
                                      refill_writer, return_pipeline)
from architecture.crc.stream import STREAM, stream_engine
from architecture.memory.channel import channel
from architecture.memory.segments import bank_reservation, segment_cursor
from architecture.sequencer.paging import resident_pages
from architecture.verification.check_cycles import edge, value


def host(f):
    link = host_link(f)()
    edge(link)
    edge(link, rst_n=1, strobe=1)
    edge(link, rst_n=1, strobe=1)
    # Hold the synchronized command through a busy cycle, then change the pins.
    edge(link, rst_n=1, cfg_busy=1, op=0, data=0xab)
    box = BOX.unpack(link.state[LINK.width:LINK.width + BOX.width])
    assert value(box.pending) and value(box.data) == 0xab
    assert value(edge(link, rst_n=1, data=0x55)) >> 6 == 0xab
    assert value(LINK.unpack(link.state[:LINK.width]).addr) == 0xab
    assert value(edge(link, rst_n=1)) & 2 == 0

    desc = stream_descriptor(f)()
    for offset, data in ((2, 0xfe), (3, 3), (4, 8)):
        edge(desc, rst_n=1, write=1, offset=offset, data=data, start_offset=6)
    edge(desc, rst_n=1, done=1, start_offset=6)
    assert value(desc.state) == 1022 | 8 << 11 | 1 << 22
    edge(desc, rst_n=1, write=1, offset=6, start_offset=6)
    assert value(desc.state) == 1022 | 8 << 11


def arbitration(f):
    port = refill_port(f)()
    contenders = dict(rst_n=1, east_req=1, west_req=1)
    for east in (0, 1, 0, 1):
        assert value(edge(port, **contenders)) >> 3 == east
        assert value(edge(port, **contenders, ready=1)) >> 3 == 2 + east
        assert value(edge(port, **contenders, ready=1, waiting=1)) & 16 == 0

    # A host transfer earns the refill the next contested grant, even after stalls.
    edge(port, rst_n=0)
    for island in (0, 1, 0, 1):
        assert value(edge(port, **contenders, user=1, ready=1)) & 16 == 0
        assert value(edge(port, **contenders, user=1, waiting=1, ready=1)) & 16 == 0
        assert value(edge(port, **contenders, user=1)) & 16 == 0
        assert value(edge(port, **contenders, user=1, ready=1)) >> 3 == 2 + island

    session = refill_session(f)()
    edge(session, rst_n=1, run=1, changed=1)
    edge(session, rst_n=1, held=1)
    assert value(session.state) == 3
    edge(session, rst_n=1, clear=1)
    assert value(session.state) == 0

    bank = bank_reservation(f)()
    edge(bank, island=1)
    for owner in (1, 0, 1):
        assert value(edge(bank, rst_n=1, first=1, second=1)) == 2 + owner
        assert value(edge(bank, rst_n=1, finished=1)) == 4 << owner
    cursor = segment_cursor(f)()
    edge(cursor, rst_n=1, start=1, origin=1022, count=7)
    assert value(edge(cursor, rst_n=1, retired=1)) == 2
    assert value(edge(cursor, rst_n=1, retired=1)) == 5
    assert value(cursor.state[:3]) == 2


def refill(f):
    cursor, writer = page_cursor(f)(), refill_writer(f)()
    pipeline, pages = return_pipeline(f)(), resident_pages(f)()
    enable = dict(rst_n=1, running=1, status=1)
    edge(writer, **enable, write=1, offset=0x60, data=4)
    edge(cursor, write=1, offset=0x66, data=7, idle=1)
    assert value(edge(cursor, write=1, offset=0x6a, data=8, idle=1)) == 1
    edge(writer, **enable, start_read=1)
    for i in range(5):
        edge(writer, **enable, grant=1)
        edge(writer, **enable)
        pins = value(edge(writer, **enable, response=1, payload=0xe0+i))
        assert (pins >> 8 & 2047) == 1024 + 4*64 + 5+i
        assert (pins >> 19 & 255) == 0xe0+i
        assert pins >> 27 & 1 and (pins >> 28 & 1) == (i == 4)
        edge(cursor, advance=i == 4)
        edge(pipeline, running=1, store=1, last_byte=i == 4)
        status = value(edge(pages, run=1, mode=1, half=1, strobe=1, offset=5+i))
        assert status & 1 and status >> 4  # parked until the final write commits
        for tick in range(1, 8):
            flags = value(edge(pipeline, running=1))
            assert flags & 1 == (tick <= 3)
            assert flags >> 1 == (i == 4 and tick <= 6)
    assert value(cursor.state[:8]) == 8
    assert value(pages.state) == 2
    assert value(edge(pages, run=1, mode=1, half=1)) >> 4 == 0
    assert value(pages.state) == 1


def dma(f):
    read, write = (channel(direction)(f)() for direction in (True, False))
    active = dict(rst_n=1, enable=1, depth=2)
    for unit in (read, write):
        edge(unit, **active, start=1, base=1023, length=3)
    edge(read, **active, ready=1)
    assert value(read.registers.address) == 1024 and value(read.registers.inflight) == 1
    assert value(edge(read, **active, ready=1, valid=1)) & 1 == 0
    assert value(edge(read, **active, ready=1, consume=1)) & 3 == 3
    edge(read, rst_n=1, depth=2)
    assert value(read.registers.inflight) == 1
    edge(read, rst_n=1, depth=2, valid=1)
    assert value(read.registers.inflight) == value(read.registers.count) == 0
    for slot in (0, 1):
        assert value(edge(write, **active, valid=1)) >> 2 == 1 + 2*slot
    assert value(edge(write, **active, valid=1)) & 7 == 1
    assert value(edge(write, **active, valid=1, ready=1)) & 7 == 7
    assert value(write.registers.count) == 2
    for _ in range(2):
        edge(write, **active, ready=1)
    edge(write, **active)
    assert value(write.registers.done) and value(write.registers.address) == 1026


def crc(f):
    unit = stream_engine(f)()
    poly = 0x04c11db7
    cfg = (3 << 70) | poly
    edge(unit, cfg=cfg)
    expected = 0xffffffff
    for bit in (1, 0, 0, 1, 1, 1, 0, 1):
        pins = value(edge(unit, enabled=1, cfg=cfg, control=2 | bit << 3))
        assert pins & 1 == 1 ^ (expected >> 31)
        feedback = bit ^ (expected >> 31)
        expected = (expected << 1 & 0xffffffff) ^ (poly if feedback else 0)
        assert value(STREAM.unpack(unit.state).crc) == expected


if __name__ == "__main__":
    for backend in (family.PyFamily(), family.SMTFamily()):
        for check in (host, arbitration, refill, dma, crc):
            check(backend)
            print("PASS", type(backend).__name__, check.__name__)

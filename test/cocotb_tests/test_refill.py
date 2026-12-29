"""Black-box refill and SRAM checks. Run unchanged on RTL and gates."""
from random import Random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge

from cocotb_tests.refill_coverage import Coverage, SITES
from cocotb_tests.test_chip import CFG, CTL, ChipPort

SELECT, DATA, FIRST, COUNT, FOCUS, COMPACT, STOP = (
    0x2060, 0x2061, 0x2066, 0x2068, 0x2069, 0x206a, 0x206b)
ALIGNED = 0x2067


def pair(half, tag, entry=0, target=0):
    """One unconditional branch and one trap. A bad row choice never retires."""
    dest = 2*(1-half) + target
    word = (1 << 14) | (1 << 11) | (1 << 8) | (dest << 6) | tag
    return (word << (20*entry)).to_bytes(5, 'little')


async def boot(dut, sites):
    port = ChipPort(dut, 0, {'streams': {}})
    dut.ena.value = 1
    dut.rst_n.value = 0
    port.link.apply()
    cocotb.start_soon(Clock(dut.clk, 20, unit='ns').start())
    await ClockCycles(dut.clk, 6)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    image = bytearray(896)
    for site in sites:
        base = 64*site
        image[base:base+5] = pair(0, 0)
        image[base+16] = 1
        image[base+31:base+33] = bytes([0x21, 0x43])
    await port.write(CTL, 6)
    for i, value in enumerate(image):
        await port.write(CFG+i, value)
    await port.write(CTL, 0)
    return port


async def observed(port, site):
    return (await port.read(0x2010+site//2) >> (4*(site%2))) & 15


@cocotb.test()
async def refill_host_scoreboard(dut):
    rng = Random(0x2071)
    port = await boot(dut, SITES)
    await port.write(CTL, 1)
    transitions = Coverage("host_branches")
    tags = Coverage("retired_tags")
    # Traverse all eight directed edges between the two halves.
    rows = (2, 0, 2, 1, 3, 0, 3, 1, 2, 0)
    order = {site: rng.sample(range(4), 4) for site in SITES}
    for page, (src, dst) in enumerate(zip(rows, rows[1:]), 1):
        for site in rng.sample(SITES, len(SITES)):
            tag = order[site][page % 4]
            record = pair(src//2, tag, src%2, dst%2)
            await port.clear()
            await port.write(SELECT, site)
            before = 9 | ((page-1)%2 << 1)
            assert await port.read(SELECT) == before | 128
            if page == 2:
                await port.write(DATA+1, 255)
                assert await port.read(SELECT) & 64
                await port.write(SELECT, site)
            for i, byte in enumerate(record):
                await ClockCycles(dut.clk, rng.randint(1, 23))
                await port.write(DATA+i, byte)
                if i == 3:
                    assert await observed(port, site) == 0
                    assert await port.read(SELECT) == before | 128
            assert await observed(port, site) == 1 << tag, (site, page)
            assert await port.read(SELECT) == before ^ 2, (site, page)
            # Retiring the next word confirms the previous branch destination.
            if page > 1:
                prev = rows[page-2]
                transitions.hit(site, prev//2, prev%2, src%2)
            tags.hit(site, tag)
    transitions.check()
    tags.check()


@cocotb.test()
async def refill_memory_scoreboard(dut):
    rng = Random(0x5a17)
    traffic = Coverage("payload_during_playback")
    sites = (4, 7)
    port = await boot(dut, sites)
    memory = {}
    for bank in range(2):
        base = bank*1024
        for i in range(16):
            memory[base+i] = rng.randrange(256)
        for i in range(2):
            for k, byte in enumerate(pair(1-i, bank+1)):
                memory[base+1014+5*i+k] = byte
    for addr, byte in sorted(memory.items()):
        await port.write(addr, byte)
    for addr, byte in memory.items():
        assert await port.read(addr) == byte, ("preload", addr)
    await port.write(CTL, 1)
    for site in sites:
        await port.write(SELECT, site)
        await port.write(FIRST, 202)
        await port.write(STOP, 203)
        await port.write(COUNT, 127)
        await port.write(COMPACT, 203)
    for i in range(96):
        addr = rng.randrange(2)*1024 + rng.randrange(16)
        if rng.randrange(3) == 0:
            memory[addr] = rng.randrange(256)
            await port.write(addr, memory[addr])
            assert await port.read(addr) == memory[addr], ("writeback", i, addr)
            traffic.hit(addr//1024, "write")
        else:
            assert await port.read(addr) == memory[addr], (i, addr)
            traffic.hit(addr//1024, "read")
        await ClockCycles(dut.clk, rng.randint(1, 9))
    for site in sites:
        await port.write(FOCUS, site)
        assert await port.read(SELECT) & 0x50 == 0x10
    await ClockCycles(dut.clk, 18000)
    for bank, site in enumerate(sites):
        await port.write(FOCUS, site)
        assert await port.read(SELECT) == 9
        assert await observed(port, site) == 1 | (2 << bank)
    for addr, byte in memory.items():
        assert await port.read(addr) == byte, addr
    traffic.check()


@cocotb.test()
async def refill_range_recovery(dut):
    faults = Coverage("range_recovery")
    port = await boot(dut, (4, 7))
    await port.write(CTL, 1)
    for site in (4, 7):
        other_bank = 128 if site == 4 else 0
        for reason, first, last, stop, start in (
            ("past_end", 203, 204, None, COMPACT),
            ("reversed", 203, 202, None, COMPACT),
            ("odd_loop", 0, 3, 2, COMPACT),
            ("loop_outside", 0, 3, 5, COMPACT),
            ("wrong_bank", other_bank, other_bank, None, ALIGNED),
        ):
            await port.write(SELECT, site)
            await port.write(FIRST, first)
            if stop is not None:
                await port.write(STOP, stop)
                await port.write(COUNT, 1)
            await port.write(start, last)
            assert await port.read(SELECT) == 0xc9, (site, first, last, stop)
            await port.write(SELECT, site)
            assert await port.read(SELECT) == 0x89
            faults.hit((site % 4)//2, reason)
        await port.clear()
        for i, byte in enumerate(pair(1, 3)):
            await port.write(DATA+i, byte)
        assert await observed(port, site) == 8
        assert await port.read(SELECT) == 11
    faults.check()


@cocotb.test()
async def refill_slot_boundaries(dut):
    slots = Coverage("sram_slots")
    port = await boot(dut, SITES)
    await port.write(CTL, 1)
    for site in SITES:
        bank = (site % 4)//2
        for fmt, start, limit in (("aligned", ALIGNED, 127), ("compact", COMPACT, 203)):
            for edge, slot in (("first", 0), ("last", limit)):
                compact = start == COMPACT
                addr = bank*1024 + (4+5*slot if compact else 8*slot)
                index = slot if compact else bank*128+slot
                half = int(slot == 0)
                tag = 2*compact + half
                for i, byte in enumerate(pair(half, tag)):
                    await port.write(addr+i, byte)
                await port.clear()
                await port.write(SELECT, site)
                await port.write(FIRST, index)
                await port.write(start, index)
                await ClockCycles(dut.clk, 128)
                assert await port.read(SELECT) == 9 | (half << 1), (site, fmt, edge)
                assert await observed(port, site) == 1 << tag, (site, fmt, edge)
                slots.hit(site, fmt, edge)
    slots.check()

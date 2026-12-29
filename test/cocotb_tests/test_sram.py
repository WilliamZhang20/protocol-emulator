"""Check address decoding, bank isolation and host auto-increment at the pins."""
from random import Random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge

from cocotb_tests.test_chip import CFG, ChipPort, CTL, NARROW


@cocotb.test()
async def sram_address_scoreboard(dut):
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    port = ChipPort(dut, 0, {"streams": {}})
    dut.ena.value = 1
    dut.rst_n.value = 0
    port.link.apply()
    await ClockCycles(dut.clk, 6)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 4)

    rng = Random(0x5A12)
    memory = bytearray(2048)
    order = list(range(len(memory)))
    rng.shuffle(order)
    for narrow in (False, True):
        await port.write(CTL, NARROW if narrow else 0)
        port.link.narrow = narrow
        # Two passes give every address a unique signature across the chip.
        for addr in range(len(memory)):
            value = (addr >> 8) ^ 0xA5 if narrow else addr & 255
            await port.mem(addr, value)
            memory[addr] = value
        for addr in order:
            got = await port.mem(addr)
            assert got == memory[addr], (narrow, addr, got, memory[addr])
        # Read consecutive addresses across every byte carry and the island seam.
        for boundary in range(256, 2048, 256):
            for addr in range(boundary - 2, boundary + 2):
                got = await port.mem(addr)
                assert got == memory[addr], (narrow, boundary, addr, got)


@cocotb.test()
async def dma_descriptor_scoreboard(dut):
    """Check both banks with endpoints disabled so valid descriptors stall."""
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    dut.ena.value = 1
    loaded = False
    # Cross the bank seam, hit the final byte, and overflow by one.
    for base, length in ((0, 0), (2047, 2), (0, 2047), (1, 2047),
                         (1023, 2), (2047, 1), (1024, 1024), (0, 1024)):
        port = ChipPort(dut, 0, {"streams": {}})
        dut.rst_n.value = 0
        port.link.apply()
        await ClockCycles(dut.clk, 6)
        await FallingEdge(dut.clk)
        dut.rst_n.value = 1
        await ClockCycles(dut.clk, 4)
        # Boot latches retain their contents across a host reset.
        if not loaded:
            await port.write(CTL, 6)
            for byte in range(896):
                await port.write(CFG + byte, 0)
            await port.write(CTL, 0)
            loaded = True
        valid = length > 0 and base + length <= 2048
        for start, offset in ((port.send, 2), (port.open_writer, 8),
                              (port.send2, 0x40), (port.open_writer2, 0x48)):
            await start(base, length)
            for index, expected in ((offset, base), (offset+2, length)):
                low = await port.read(CTL + index)
                high = await port.read(CTL + index + 1)
                assert low | high << 8 == expected, (index, base, length)
        for status in (1, 0x45):
            flags = await port.read(CTL + status)
            assert flags & 0x78 == (0x50 if valid else 0x28), (base, length, status, flags)
        assert await port.written() == 0

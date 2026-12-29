"""Check address decoding, bank isolation and host auto-increment at the pins."""
from random import Random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge

from cocotb_tests.test_chip import ChipPort, CTL, NARROW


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

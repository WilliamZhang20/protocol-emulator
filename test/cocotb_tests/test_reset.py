"""Pin-only checks for clock loss, reset and deselection."""
from random import Random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, Timer

from cocotb_tests.test_chip import BB_OE, BB_VAL, CFG, CTL, ChipPort
from cocotb_tests.test_refill import DATA, SELECT, pair


@cocotb.test()
async def reset_isolation(dut):
    """A pulse wholly between clock edges must retire every old pad owner."""
    rng = Random(0x51A7)
    port = ChipPort(dut, 0, {'streams': {}})
    dut.clk.value = 0
    dut.ena.value = 1
    dut.rst_n.value = 0
    port.link.apply()

    async def isolated():
        await Timer(3, unit='ns')
        for pin in (dut.uio_oe, dut.uio_out, dut.uo_out):
            assert int(pin.value) == 0, (pin._name, str(pin.value))

    async def resume():
        port.addr = None
        clock = cocotb.start_soon(Clock(dut.clk, 20, unit='ns').start(start_high=False))
        for _ in range(2):
            await ClockCycles(dut.clk, 1)
            await isolated()
        await port.write(CTL, 1)
        assert not (await port.read(CTL + 1) & 0x80)
        assert await port.read(CTL + BB_OE) == 0
        assert int(dut.uio_oe.value) == 0
        return clock

    async def interrupt(clock, signal, expected):
        await FallingEdge(dut.clk)
        clock.cancel()
        await Timer(rng.randrange(1, 10), unit='ns')
        assert int(dut.uio_oe.value) == expected
        signal.value = 0
        await isolated()
        await Timer(rng.randrange(2, 25), unit='ns')
        signal.value = 1
        await isolated()
        return await resume()

    await isolated()
    dut.rst_n.value = 1
    await isolated()
    clock = await resume()
    for signal in (dut.rst_n, dut.ena):
        await port.write(CTL + BB_VAL, 0xff)
        await port.write(CTL + BB_OE, 15)
        clock = await interrupt(clock, signal, 0xe1)

        await port.write(CTL, 6)
        for i in range(rng.randrange(1, 896)):
            await port.write(CFG + i, rng.randrange(256))
        clock = await interrupt(clock, signal, 0)

        # Enable pad 0, run a paged serial site, then interrupt a partial refill.
        image = bytearray(896)
        image[861:864] = bytes([17, 0x10, 4])
        image[256:261] = pair(0, 0)
        image[272] = 1
        await port.write(CTL, 6)
        for i, data in enumerate(image):
            await port.write(CFG + i, data)
        await port.write(CTL, 1)
        await port.send(0, 32)
        await port.write(SELECT, 4)
        for i in range(rng.randrange(1, 5)):
            await port.write(DATA + i, rng.randrange(256))
        clock = await interrupt(clock, signal, 1)
        assert not (await port.read(CTL + 1) & 0x78)
    clock.cancel()

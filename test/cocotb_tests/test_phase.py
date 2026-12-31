"""Pin-level scoreboards for row selection, branching and logic outputs."""
from random import Random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge

from cocotb_tests.test_chip import ChipPort, CFG, CTL, PAD_PINS


class Pins:
    pattern = 0

    def pads(self):
        return sum(((self.pattern >> i) & 1) << pad for i, pad in enumerate(PAD_PINS))


def image(rotation):
    data = bytearray(896)
    base = 4 * 64  # S4 has four local GPIO selectors.
    # SHIFT on event 3, step every clock, advance cyclically, tag the completed row.
    words = [(6 << 17) | (5 << 14) | (1 << 11) | (((pc+1) % 4) << 4) | pc
             for pc in range(4)]
    data[base:base+10] = sum(w << (20*i) for i, w in enumerate(words)).to_bytes(10, "little")
    data[base+13] = sum(((pc+rotation) % 4) << (2*pc) for pc in range(4))
    data[base+14:base+16] = bytes([0x10, 0x32])
    data[base+24:base+27] = sum((12+i) << (6*i) for i in range(4)).to_bytes(3, "little")
    data[base+31:base+33] = bytes([0x21, 0x43])
    data[base+48] = 1
    # Three independent levels and a registered host pulse. Default DATA is zero.
    data[856:861] = ((1 << 10) | (2 << 20) | (24 << 30)).to_bytes(5, "little")
    return data


async def start(dut):
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    port = ChipPort(dut, 0, {"streams": {}})
    pins = Pins()
    port.link.bus = pins
    dut.ena.value = 1
    dut.rst_n.value = 0
    port.link.apply()
    await ClockCycles(dut.clk, 6)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 4)
    return port, pins


async def program(port, data):
    await port.write(CTL, 6)
    for offset, value in enumerate(data):
        await port.write(CFG + offset, value)
    await port.write(CTL, 0)
    await ClockCycles(port.dut.clk, 12)
    await port.write(CTL, 1)


@cocotb.test()
async def phase_data_scoreboard(dut):
    port, pins = await start(dut)
    checked = set()
    for rotation in range(4):
        await program(port, image(rotation))
        for pattern in (1, 2, 4, 7):
            pins.pattern = pattern
            for pc in range(4):
                await port.clear()
                assert not (await port.read(CTL + 0x22) & 16)
                if pattern == 7:
                    await port.write(CTL + 0x1C, 1)
                else:
                    await port.fire(0)
                assert await port.read(CTL + 0x22) & 16, (rotation, pc, pattern)
                assert await port.read(CTL + 0x12) & 15 == 1 << pc
                got = await port.read(CTL + 0x34)
                source = (pc + rotation) % 4
                expected = (pattern << 1) >> source & 1
                assert got == expected, (pc, source, pattern, got, expected)
                checked.add((pc, source, pattern))
    assert len(checked) == 64


@cocotb.test()
async def logic_output_scoreboard(dut):
    """Distinguish local, adjacent and upper registers at all four logic sites."""
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    port = ChipPort(dut, 0, {"streams": {}})
    dut.ena.value = 1
    dut.rst_n.value = 0
    port.link.apply()
    await ClockCycles(dut.clk, 6)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 4)
    for pattern in (0xA3, 0x5C):
        data = bytearray(896)
        low, high = pattern & 15, pattern >> 4
        adjacent = (low >> 1) | ((low & 1) << 3)
        # Constant LUTs isolate tap selection from input routing and truth-table order.
        tables = sum(0xFFFF << (30*i) for i in range(8) if pattern >> i & 1)
        expected = {0: low, 2: adjacent, 5: high, 10: high}
        for site, select in ((0, 0), (2, 0xF0), (5, 0x0F), (10, 0xFF)):
            base = site * 64
            config = (tables | (select << 240)).to_bytes(36, "little")
            data[base+46:base+64] = config[:18]
            data[base+6:base+24] = config[18:]
        await port.write(CTL, 6)
        for offset, value in enumerate(data):
            await port.write(CFG + offset, value)
        await port.write(CTL, 1)
        await ClockCycles(dut.clk, 16)
        await port.clear()
        for site, want in expected.items():
            flags = await port.read(CTL + 0x10 + site//2)
            got = (flags >> (4*(site % 2))) & 15
            assert got == want, (site, pattern, got, want)

    # C selects the rotated host flag. The four low LUTs expose H[3:0].
    data = bytearray(896)
    tables = sum(((7 << 20) | 0xF0F0) << (30*i) for i in range(4))
    held = dict.fromkeys((0, 2, 5, 10), 0)
    for site in held:
        base = site * 64
        data[base+46:base+64] = tables.to_bytes(18, "little")
    await port.write(CTL, 6)
    for offset, value in enumerate(data):
        await port.write(CFG + offset, value)
    await port.write(CTL, 1)
    await ClockCycles(dut.clk, 16)
    for index, site in enumerate(held):
        for mask, value in ((15, 15), (0, 0), (5, 0), (10, 5), (15, 1 << index)):
            # Upper bits must not change the mask or leak into a neighbor.
            word = (0xFF00 if value else 0) | (mask << 4) | value
            await port.param(site, 0, word)
            held[site] = (held[site] & ~mask) | (value & mask)
            await ClockCycles(dut.clk, 8)
            await port.clear()
            for other, want in held.items():
                flags = await port.read(CTL + 0x10 + other//2)
                got = (flags >> (4*(other % 2))) & 15
                assert got == want, (site, mask, value, other, got, want)


@cocotb.test()
async def branch_scoreboard(dut):
    """Observe each WAIT destination through the following retirement tag."""
    port, pins = await start(dut)
    rng = Random(0xB12A)
    checked = set()
    for pred in range(8):
        data = bytearray(896)
        data[856:861] = ((1 << 10) | (2 << 20) | (24 << 30)).to_bytes(5, "little")
        trigger = 1 if pred == 2 else 0
        bindings = [rng.choice((13, 14)) for _ in range(6)]
        bindings[trigger] = 15
        if pred >= 2:
            bindings[pred - 2] = 12
        rings = {}
        for site in (1, 4):  # T1 and S4
            base = site * 64
            ring = rings[site] = rng.sample(range(4), 4)
            code = 0
            for i, pc in enumerate(ring):
                word = ((trigger + 2) << 14 | pred << 8 |
                        ring[i-1] << 6 | ring[(i+1) % 4] << 4 | pc)
                code |= word << (20 * pc)
            data[base:base+10] = code.to_bytes(10, "little")
            data[base+14:base+16] = bytes([0x10, 0x32])
            routes = sum(v << (6*i) for i, v in enumerate(bindings))
            data[base+24:base+29] = routes.to_bytes(5, "little")
            data[base+31:base+33] = bytes([0x21, 0x43])
        await program(port, data)
        expected = dict.fromkeys(rings, 0)
        pending = {}
        for level in [0]*4 + [1]*4 + rng.choices((0, 1), k=17):
            pins.pattern = rng.randrange(4) * 2 + level
            await port.clear()
            await port.fire(0)
            taken = pred if pred < 2 else level
            for site, ring in rings.items():
                flags = await port.read(CTL + 0x10 + site//2)
                tag = flags >> (4*(site % 2)) & 15
                pc = expected[site]
                assert tag == 1 << pc, (site, pred, level, pc, tag)
                if site in pending:
                    checked.add(pending[site])
                pending[site] = (site, pc, pred, taken)
                expected[site] = ring[(ring.index(pc) + (1 - 2*taken)) % 4]
    assert len(checked) == 2 * 4 * (2 + 6*2)


async def check_pad_frame(dut, period, symbols):
    for _ in range(4 * period):
        await FallingEdge(dut.clk)
        if not int(dut.uio_out.value[0]):
            break
    else:
        raise AssertionError('no start on pad 0')
    await ClockCycles(dut.clk, period // 2)
    for index, expected in enumerate(symbols):
        assert int(dut.uio_oe.value[0])
        assert int(dut.uio_out.value[0]) == expected, (index, symbols)
        await ClockCycles(dut.clk, period)


@cocotb.test()
async def serial_boundary_scoreboard(dut):
    """Check offset sampling and threshold-one packing through the host and pads."""
    port, pins = await start(dut)
    data = image(0)
    data[4*64 + 48] |= 1 << 5  # Hold the previous symbol across the first step.
    await program(port, data)
    pins.pattern = 1
    for expected in (0, 1, 0, 0):
        await port.fire(0)
        assert await port.read(CTL + 0x22) & 16
        assert await port.read(CTL + 0x34) == expected

    # T1 clocks S4 through switch 0. West DMA feeds the variable-width shifter.
    data = bytearray(896)
    period = 16
    data[64:67] = ((4 << 17) | (1 << 14) | (1 << 11) | (1 << 8)).to_bytes(3, 'little')
    data[95:97] = bytes([0x51, 0xfe])
    data[112:116] = bytes([period, 0, period, 0])
    data[773], data[776] = 8, 0x10  # Switch 1 west, switch 0 south.
    data[256:259] = ((7 << 17) | (5 << 14) | (6 << 11) | (1 << 8)).to_bytes(3, 'little')
    data[282:284] = (8 | (8 << 6)).to_bytes(2, 'little')
    data[287:290] = bytes([0x11, 0x68, 64])
    data[299], data[303] = 1, 32  # One-bit runs, no CRC trailer.
    data[304], data[309], data[852] = 8, 0x81, 5
    # Drive pad 0 from the third tap of S4.
    data[861:864] = (17 | (20 << 12) | (1 << 18)).to_bytes(3, 'little')
    await program(port, data)
    payload = 0x35
    await port.mem(0, payload)
    await port.send(0, 1)
    bits = [int(bit) for bit in f'{payload:08b}']
    await check_pad_frame(dut, period, [v for bit in bits for v in (bit, 1 - bit)])
    assert await port.reader_finished()


@cocotb.test()
async def serial_parity_scoreboard(dut):
    """Change alignment between frames and check the selected trailer on pad 0."""
    port, _ = await start(dut)
    data = bytearray(896)
    base, period = 4 * 64, 32
    data[base:base+3] = ((7 << 17) | (1 << 14)).to_bytes(3, 'little')
    data[base+31:base+34] = bytes([0x11, 0x68, 0xc3])
    data[base+48:base+50] = bytes([11, period])
    data[861:864] = (17 | (20 << 12) | (1 << 18)).to_bytes(3, 'little')
    # Each map tests one address bit, so all eight selectors are distinguishable.
    for bit, mask in enumerate((0xaa, 0xcc, 0xf0)):
        data[base+18] = mask
        await program(port, data)
        for shift in range(8):
            await port.param(4, 0, 8 - shift)
            for payload in (0x96, 0x97):
                await port.param(4, 7, payload)
                bits = [(payload >> i) & 1 for i in range(8)]
                trailer = sum(bits) % 2 if shift & (1 << bit) else 1
                await check_pad_frame(dut, period, [0, *bits, trailer, 1])

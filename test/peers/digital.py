"""Independent digital pin monitors from the Spatial held-out suite."""
from cocotb.triggers import ClockCycles, RisingEdge


class BleSyncProbe:
    def __init__(self, bus, dut, name, line, bit):
        self.bus, self.dut, self.line, self.bit = bus, dut, line, bit
        self.received, self.problems = [], []

    def tasks(self):
        return [self.listen()]

    async def listen(self):
        previous = 1
        while True:
            await RisingEdge(self.dut.clk)
            current = self.bus.level(self.line)
            if previous == 1 and current == 0:
                await ClockCycles(self.dut.clk, self.bit // 2)
                samples = []
                for _ in range(40):
                    samples.append(self.bus.level(self.line))
                    await ClockCycles(self.dut.clk, self.bit)
                if samples[:8] != [0, 1] * 4:
                    self.problems.append('incorrect LE 1M preamble')
                    return
                address = sum(x << i for i, x in enumerate(samples[8:]))
                if address != 0x8E89BED6:
                    self.problems.append(f'incorrect advertising access address {address:#x}')
                    return
                self.received.append(1)
                return
            previous = current


class CecHeaderProbe:
    def __init__(self, bus, dut, name, line, slot):
        self.bus, self.dut, self.line, self.slot = bus, dut, line, slot
        self.received, self.problems = [], []

    def tasks(self):
        return [self.listen()]

    async def listen(self):
        previous = 1
        while True:
            await RisingEdge(self.dut.clk)
            level = self.bus.level(self.line)
            if previous == 1 and level == 0:
                await ClockCycles(self.dut.clk, self.slot // 2)
                levels, driven = [], []
                for _ in range(95):
                    levels.append(self.bus.level(self.line))
                    driven.append(self.bus.chip_driven(self.line))
                    await ClockCycles(self.dut.clk, self.slot)
                if levels[:15] != [0] * 12 + [1] * 3:
                    self.problems.append('bad CEC start pulse')
                    return
                bits = []
                for i in range(15, 95, 8):
                    slot = levels[i:i + 8]
                    if slot == [0] * 2 + [1] * 6:
                        bits.append(1)
                    elif slot == [0] * 5 + [1] * 3:
                        bits.append(0)
                    else:
                        self.problems.append(f'bad CEC data cell {slot}')
                        return
                value = sum(b << (7 - i) for i, b in enumerate(bits[:8]))
                if bits[9] != 1 or any(driven[89:95]):
                    self.problems.append('CEC initiator must release ACK')
                    return
                self.received.extend([value, bits[8]])
                return
            previous = level


class QiEnvelopeProbe:
    def __init__(self, bus, dut, name, line, half):
        self.bus, self.dut, self.line, self.half = bus, dut, line, half
        self.received, self.problems = [], []

    def tasks(self):
        return [self.listen()]

    async def listen(self):
        previous = 1
        while True:
            await RisingEdge(self.dut.clk)
            current = self.bus.level(self.line)
            if previous == 1 and current == 0:
                await ClockCycles(self.dut.clk, self.half // 2)
                samples = []
                for _ in range(88):
                    samples.append(self.bus.level(self.line))
                    await ClockCycles(self.dut.clk, self.half)
                bits, previous = [], 1
                for a, b in zip(samples[::2], samples[1::2]):
                    if a == previous:
                        self.problems.append('missing transition at Qi bit boundary')
                        return
                    bits.append(int(a != b))
                    previous = b
                if bits[:11] != [1] * 11:
                    self.problems.append('bad Qi preamble')
                    return
                decoded = []
                for i in range(11, 44, 11):
                    frame = bits[i:i + 11]
                    value = sum(b << j for j, b in enumerate(frame[1:9]))
                    if frame[0] != 0 or frame[10] != 1 or sum(frame[1:10]) % 2 != 1:
                        self.problems.append('invalid Qi start, stop or odd parity')
                        return
                    decoded.append(value)
                if decoded[0] ^ decoded[1] != decoded[2]:
                    self.problems.append('Qi checksum mismatch')
                    return
                self.received.extend(decoded)
                return
            previous = current


class SdCmdProbe:
    def __init__(self, bus, dut, name, clock, command):
        self.bus, self.dut, self.clock, self.command = bus, dut, clock, command
        self.received, self.problems = [], []

    def tasks(self):
        return [self.listen()]

    async def listen(self):
        previous, bits = 0, []
        while True:
            await RisingEdge(self.dut.clk)
            clock = self.bus.level(self.clock)
            if clock and not previous:
                bit = self.bus.level(self.command)
                if bits or bit == 0:
                    bits.append(bit)
                if len(bits) == 48:
                    self.check(bits)
                    bits = []
            previous = clock

    def check(self, bits):
        cmd = sum(b << (5 - i) for i, b in enumerate(bits[2:8]))
        argument = sum(b << (31 - i) for i, b in enumerate(bits[8:40]))
        crc = 0
        for bit in bits[:40]:
            fb = bit ^ ((crc >> 6) & 1)
            crc = (crc << 1) & 0x7f
            if fb:
                crc ^= 0x09
        got = sum(b << (6 - i) for i, b in enumerate(bits[40:47]))
        if bits[0:2] != [0, 1] or bits[47] != 1 or crc != got:
            self.problems.append(f'invalid native SD token: prefix={bits[:2]}, crc={got:#x} expected={crc:#x}, end={bits[47]}')
        elif cmd != 0 or argument != 0:
            self.problems.append(f'expected CMD0 argument 0, got CMD{cmd} {argument:#x}')
        else:
            self.received.append(cmd)


class CecStartProbe:
    """Measure the start pulse in system clocks on the open-drain pad."""
    def __init__(self, bus, dut, name, line):
        self.bus, self.dut, self.line = bus, dut, line
        self.received, self.problems = [], []

    def tasks(self):
        return [self.listen()]

    async def listen(self):
        width = 0
        while True:
            await RisingEdge(self.dut.clk)
            if not self.bus.level(self.line):
                width += 1
            elif width:
                # GRID15 baseline: 37000 timer cycles plus the registered tick.
                if width != 37001:
                    self.problems.append(f'CEC low lasted {width} clocks, expected 37001')
                self.received.append(1)
                return


class SdFourLaneProbe:
    def __init__(self, bus, dut, name, clock, d0, d1, d2, d3, observed=None):
        self.bus, self.dut, self.name = bus, dut, name
        self.clock, self.data, self.observed = clock, [d0, d1, d2, d3], observed
        self.queue, self.received, self.problems = [], [], []

    def tasks(self):
        return [self.run()]

    def write(self, data):
        self.queue.append(data)

    def set(self, pin, value):
        self.bus.drive[(pin, self.name)] = value

    async def run(self):
        self.set(self.clock, 0)
        while True:
            while not self.queue:
                await RisingEdge(self.dut.clk)
            data = self.queue.pop(0)
            if len(data) != 4:
                self.problems.append('expected exactly four lane bytes')
                return
            # The first edge arms the shifters; the next eight edges sample
            # payload. The logic chain discards this initial zero naturally.
            for pin in self.data:
                self.set(pin, 0)
            await ClockCycles(self.dut.clk, 20)
            self.set(self.clock, 1)
            await ClockCycles(self.dut.clk, 20)
            self.set(self.clock, 0)
            for i in range(7, -1, -1):
                for p, b in zip(self.data, data):
                    self.set(p, (b >> i) & 1)
                await ClockCycles(self.dut.clk, 20)
                self.set(self.clock, 1)
                await ClockCycles(self.dut.clk, 20)
                self.set(self.clock, 0)
            await ClockCycles(self.dut.clk, 12)
            if self.observed is None:
                continue
            # q7 is the oldest bit. Shift seven zeroes in to observe the
            # complete captured byte, independently of the test input.
            captured = self.bus.level(self.observed)
            for _ in range(7):
                for pin in self.data:
                    self.set(pin, 0)
                await ClockCycles(self.dut.clk, 20)
                self.set(self.clock, 1)
                await ClockCycles(self.dut.clk, 20)
                self.set(self.clock, 0)
                await ClockCycles(self.dut.clk, 12)
                captured = (captured << 1) | self.bus.level(self.observed)
            self.received.append(captured)

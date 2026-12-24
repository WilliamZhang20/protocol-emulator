"""Independent four-lane stimulus for the two-samples-per-clock experiment."""
from cocotb.triggers import ClockCycles, RisingEdge


class SdInterleavedProbe:
    def __init__(self, bus, dut, name, clock, d0, d1, d2, d3):
        self.bus, self.dut, self.name, self.clock = bus, dut, name, clock
        self.data = [d0, d1, d2, d3]
        self.queue, self.received, self.problems = [], [], []

    def tasks(self):
        return [self.run()]

    def write(self, data):
        self.queue.append(data)

    async def run(self):
        self.bus.drive[(self.clock, self.name)] = 0
        while not self.queue:
            await RisingEdge(self.dut.clk)
        values = self.queue.pop(0)
        # One framing edge starts the shifters; eight carry data; three
        # trailing edges drain a whole number of interleaved bytes.
        for i in [8, *range(7, -1, -1), -1, -1, -1]:
            for pin, byte in zip(self.data, values):
                self.bus.drive[(pin, self.name)] = (byte >> i) & 1 if i >= 0 else 0
            await ClockCycles(self.dut.clk, 30)
            self.bus.drive[(self.clock, self.name)] = 1
            await ClockCycles(self.dut.clk, 30)
            self.bus.drive[(self.clock, self.name)] = 0
        await ClockCycles(self.dut.clk, 50)
        self.received.append(1)

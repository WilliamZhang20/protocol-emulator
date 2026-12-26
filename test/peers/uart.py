"""A UART device: a terminal or another microcontroller on the serial lines.

It receives 8N1 frames on `from_chip` and sends them on `to_chip`, `bit`
cycles per bit. As a referee it checks that the chip holds every bit steady
across the middle half of its bit time (a wrong baud rate or a glitch fails
this) and that every stop bit is 1.
"""

from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge


class UartDevice:
    def __init__(self, bus, dut, name, from_chip, to_chip, bit, parity="none", cts=None, rts=None, tx_period=None, break_clocks=0, bad_stop=False, pause_after=0):
        self.bus, self.dut, self.name = bus, dut, name
        # Spatial string arguments arrive as UTF-8 byte lists in the test plan.
        if isinstance(parity, list):
            parity = bytes(parity).decode("utf-8")
        if parity not in ("none", "even", "odd"):
            raise ValueError("UART parity must be none, even or odd")
        self.pause_after = pause_after
        self.bad_stop = bad_stop
        self.break_clocks = break_clocks
        self.cts, self.rts, self.period = cts, rts, tx_period or bit
        self.parity = parity
        self.rx_pad, self.tx_pad, self.bit = from_chip, to_chip, bit
        self.received, self.outbox, self.problems = [], [], []

    def tasks(self):
        return [self._listen(), self._transmit()] + ([self._flow()] if self.cts is not None else [])

    async def _flow(self):
        # Stall before the first start and withdraw permission mid-frame.
        key = (self.cts, self.name)
        for frame in range(2):
            self.bus.drive[key] = 1
            for cycle in range(12 * self.bit):
                await RisingEdge(self.dut.clk)
                if not self.bus.level(self.rx_pad) and (frame == 0 or cycle >= 8 * self.bit):
                    self.problems.append("unexpected start")
            self.bus.drive[key] = 0
            while self.bus.level(self.rx_pad):
                await RisingEdge(self.dut.clk)
            await ClockCycles(self.dut.clk, 3 * self.bit)

    def write(self, data):
        self.outbox.extend(data)

    async def _listen(self):
        if self.bit == 1:
            await self._listen_one()
            return
        while True:
            await RisingEdge(self.dut.clk)
            if self.bus.level(self.rx_pad) == 0:
                # The next start bit can begin exactly when the previous
                # frame's stop-bit sampling finishes. If so, this coroutine
                # resumes after that falling edge and would otherwise miss
                # the start while awaiting the next rising edge.
                while self.bus.level(self.rx_pad) == 0:
                    await self._receive_frame()

    async def _listen_one(self):
        """One cycle per bit: read the line at every falling edge (mid-cycle,
        settled), never right after a rising edge, where a level the chip
        drives from that edge may not be visible yet; a frame is the falling
        edge that sees a start bit and the next nine."""
        while True:
            await FallingEdge(self.dut.clk)
            if self.bus.level(self.rx_pad) != 0:
                continue
            byte = 0
            for i in range(8):
                await FallingEdge(self.dut.clk)
                byte |= self.bus.level(self.rx_pad) << i
            if self.parity != "none":
                await FallingEdge(self.dut.clk)
                expected = (byte.bit_count() & 1) ^ (self.parity == "odd")
                if self.bus.level(self.rx_pad) != expected:
                    self.problems.append(f"wrong {self.parity} parity after 0x{byte:02X}")
            await FallingEdge(self.dut.clk)
            if self.bus.level(self.rx_pad) != 1:
                self.problems.append(f"the stop bit after 0x{byte:02X} was 0")
            self.received.append(byte)

    async def _sample_bit(self, label):
        """Sample the bit near its midpoint and check stability when the bit
        period leaves enough cycles for three independent samples."""
        if self.bit == 1:
            await FallingEdge(self.dut.clk)
            sample = self.bus.level(self.rx_pad)
            await RisingEdge(self.dut.clk)
            return sample
        if self.bit < 4:
            half = self.bit // 2
            await ClockCycles(self.dut.clk, half)
            sample = self.bus.level(self.rx_pad)
            await ClockCycles(self.dut.clk, self.bit - half)
            return sample
        quarter = self.bit // 4
        samples = []
        for _ in range(3):
            await ClockCycles(self.dut.clk, quarter)
            samples.append(self.bus.level(self.rx_pad))
        await ClockCycles(self.dut.clk, self.bit - 3 * quarter)
        if len(set(samples)) > 1:
            self.problems.append(
                f"{label} bit changed in the middle of its bit time "
                f"(baud rate mismatch?): samples={samples}"
            )
        return samples[1]

    async def _receive_frame(self):
        if await self._sample_bit("start") != 0:
            self.problems.append("a start bit was shorter than half a bit")
            return
        byte = 0
        for i in range(8):
            byte |= await self._sample_bit(f"data {i}") << i
        if self.parity != "none":
            expected = (byte.bit_count() & 1) ^ (self.parity == "odd")
            if await self._sample_bit("parity") != expected:
                self.problems.append(f"wrong {self.parity} parity after 0x{byte:02X}")
        if await self._sample_bit("stop") != 1:
            self.problems.append(f"the stop bit after 0x{byte:02X} was 0")
        self.received.append(byte)

    async def _transmit(self):
        if self.break_clocks:
            await ClockCycles(self.dut.clk, 3000)
            self.bus.drive[(self.tx_pad, self.name)] = 0
            await ClockCycles(self.dut.clk, self.break_clocks)
            del self.bus.drive[(self.tx_pad, self.name)]
        sent = 0
        while True:
            if not self.outbox:
                await ClockCycles(self.dut.clk, 8)
                continue
            if self.rts is not None:
                if sent == self.pause_after and not self.bus.level(self.rts):
                    self.problems.append("expected RTS pause before terminal write")
                while self.bus.level(self.rts):
                    await RisingEdge(self.dut.clk)
            sent += 1
            byte = self.outbox.pop(0)
            parity = [] if self.parity == "none" else [(byte.bit_count() & 1) ^ (self.parity == "odd")]
            for level in [0, *((byte >> i) & 1 for i in range(8)), *parity, int(not self.bad_stop)]:
                self.bus.drive[(self.tx_pad, self.name)] = level
                await ClockCycles(self.dut.clk, self.period)
            del self.bus.drive[(self.tx_pad, self.name)]

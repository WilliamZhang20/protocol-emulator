"""A framed asynchronous serial device, parameterized: the general case of a
UART, for held-out protocol tests (the coverage matrix's generated
protocols). It is written from the frame description alone, not from any
Spatial program.

A frame on the wire: `pre` framing bits of value `pre_value`, `bits` data
bits (`msb` first if msb else least significant first), an optional parity
bit (`parity` even or odd, over the data bits), `post` framing bits of
value `post_value`. The line idles at `post_value`; a frame starts with the
edge into `pre_value` (pre_value != post_value is required, as for any
start-bit protocol).

As a referee it checks that the chip holds every bit steady over the
middle half of its bit time, that the framing bits after the data have
their value, and the parity.
"""

from cocotb.triggers import ClockCycles, RisingEdge


class SerialDevice:
    def __init__(self, bus, dut, name, from_chip, to_chip, bit, bits=8, msb=0, parity="none",
                 pre=1, pre_value=0, post=1, post_value=1):
        if isinstance(parity, list):
            parity = bytes(parity).decode("utf-8")
        if parity not in ("none", "even", "odd"):
            raise ValueError("serial parity must be none, even or odd")
        if pre_value == post_value or pre < 1 or post < 1:
            raise ValueError("a start-bit frame needs pre >= 1, post >= 1 and pre_value != post_value")
        if not 1 <= bits <= 8:
            raise ValueError("serial words are 1 to 8 bits")
        self.bus, self.dut, self.name = bus, dut, name
        self.rx_pad, self.tx_pad, self.bit = from_chip, to_chip, bit
        self.bits, self.msb, self.parity = bits, msb, parity
        self.pre, self.pre_value, self.post, self.post_value = pre, pre_value, post, post_value
        self.received, self.outbox, self.problems = [], [], []

    def tasks(self):
        return [self._listen(), self._transmit()]

    def write(self, data):
        self.outbox.extend(data)

    def _order(self):
        return range(self.bits - 1, -1, -1) if self.msb else range(self.bits)

    def _parity_bit(self, word):
        return (word.bit_count() & 1) ^ (self.parity == "odd")

    async def _listen(self):
        while True:
            await RisingEdge(self.dut.clk)
            while self.bus.level(self.rx_pad) == self.pre_value:
                await self._receive_frame()

    async def _sample_bit(self, label):
        if self.bit < 4:
            half = self.bit // 2
            await ClockCycles(self.dut.clk, max(half, 1) if self.bit > 1 else 1)
            sample = self.bus.level(self.rx_pad)
            if self.bit - max(half, 1) > 0:
                await ClockCycles(self.dut.clk, self.bit - max(half, 1))
            return sample
        quarter = self.bit // 4
        samples = []
        for _ in range(3):
            await ClockCycles(self.dut.clk, quarter)
            samples.append(self.bus.level(self.rx_pad))
        await ClockCycles(self.dut.clk, self.bit - 3 * quarter)
        if len(set(samples)) > 1:
            self.problems.append(f"{label} bit changed in the middle of its bit time: samples={samples}")
        return samples[1]

    async def _receive_frame(self):
        for i in range(self.pre):
            if await self._sample_bit(f"start {i}") != self.pre_value:
                self.problems.append(f"start bit {i} was not {self.pre_value}")
                return
        word = 0
        for i in self._order():
            word |= await self._sample_bit(f"data {i}") << i
        if self.parity != "none" and await self._sample_bit("parity") != self._parity_bit(word):
            self.problems.append(f"wrong {self.parity} parity after 0x{word:02X}")
        for i in range(self.post):
            if await self._sample_bit(f"stop {i}") != self.post_value:
                self.problems.append(f"stop bit {i} after 0x{word:02X} was not {self.post_value}")
        self.received.append(word)

    async def _transmit(self):
        self.bus.drive[(self.tx_pad, self.name)] = self.post_value
        while True:
            if not self.outbox:
                await ClockCycles(self.dut.clk, 8)
                continue
            word = self.outbox.pop(0) & ((1 << self.bits) - 1)
            levels = [self.pre_value] * self.pre + [(word >> i) & 1 for i in self._order()]
            if self.parity != "none":
                levels.append(self._parity_bit(word))
            levels += [self.post_value] * self.post
            for level in levels:
                self.bus.drive[(self.tx_pad, self.name)] = level
                await ClockCycles(self.dut.clk, self.bit)

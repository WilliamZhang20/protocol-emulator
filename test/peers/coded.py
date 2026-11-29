"""A line-coded frame receiver, parameterized: the held-out matrix's
reference for coded packet links (USB-, HDLC-, CAN- and Ethernet-like
framing). Written from the coding definitions alone, not from any program:

- line code `nrz`, `nrzi` (a 0 toggles the line, a 1 keeps it) or
  `manchester` (IEEE 802.3: a 1 is low then high, every bit has a mid-bit
  transition);
- bit stuffing after `stuff` ones in a row (0: none): the sender inserts a
  0, which the receiver drops (a 1 there is a stuffing error);
- the frame: `sync` bytes, then `length` payload bytes, bytes least
  significant bit first; then a CRC of `width` bits with polynomial `poly`,
  a bit-serial register starting at all ones (`init_ones`) or 0, fed the
  bits after the sync bytes in wire order, sent as its complement, most
  significant bit first.

It also sends (`to_chip`, `write(payload)`): the same frame built from
the same definitions, for a chip that receives coded frames. `flip` = n corrupts payload bit
n of every frame sent after its CRC is computed (a line error the
receiver's CRC must catch).

The line idles at `idle`; a frame starts with the first change away from
it, at a bit boundary (the sync's first bit must make one). The device
samples every bit in the middle of its half (Manchester: both halves).
`received` holds each correct frame's payload bytes; a wrong CRC, a
stuffing error or a Manchester violation is a problem.
"""

from cocotb.triggers import RisingEdge


class CodedDevice:
    def __init__(self, bus, dut, name, from_chip=None, bit=8, length=1, code="nrz", stuff=0, idle=1,
                 sync=1, width=16, poly=0x8005, init_ones=1, to_chip=None, flip=-1):
        if isinstance(code, list):
            code = bytes(code).decode("utf-8")
        if code not in ("nrz", "nrzi", "manchester"):
            raise ValueError("code must be nrz, nrzi or manchester")
        if code == "manchester" and bit % 2:
            raise ValueError("a Manchester bit needs an even number of clocks")
        self.bus, self.dut, self.name = bus, dut, name
        self.pad, self.bit, self.length, self.code = from_chip, bit, length, code
        self.stuff, self.idle, self.sync = stuff, idle, sync
        self.width, self.poly, self.init_ones = width, poly, init_ones
        self.received, self.problems = [], []
        self.to_chip, self.out_frames, self.flip = to_chip, [], flip

    def tasks(self):
        return ([self._listen()] if self.pad is not None else []) + ([self._send()] if self.to_chip is not None else [])

    def line_bits(self, payload):
        """The levels of one frame, one per half bit (Manchester) or bit."""
        bits = []
        for byte in [0x80] * self.sync + payload:
            bits += [(byte >> i) & 1 for i in range(8)]
        bits += self._crc_tail(bits[8 * self.sync:])
        if self.flip >= 0:                      # a line error: one payload bit, after the CRC
            bits[8 * self.sync + self.flip] ^= 1
        if self.stuff:
            out, ones = [], 0
            for b in bits:
                out.append(b)
                ones = ones + 1 if b else 0
                if ones == self.stuff:
                    out.append(0)
                    ones = 0
            bits = out
        if self.code == "nrzi":
            level, out = self.idle, []
            for b in bits:
                level = level if b else 1 - level
                out.append(level)
            return out
        if self.code == "manchester":
            return [x for b in bits for x in ((0, 1) if b else (1, 0))]
        return bits

    async def _send(self):
        self.bus.drive[(self.to_chip, self.name)] = self.idle
        while True:
            await RisingEdge(self.dut.clk)
            if not self.out_frames:
                continue
            step = self.bit // 2 if self.code == "manchester" else self.bit
            for level in self.line_bits(self.out_frames.pop(0)):
                self.bus.drive[(self.to_chip, self.name)] = level
                for _ in range(step):
                    await RisingEdge(self.dut.clk)
            self.bus.drive[(self.to_chip, self.name)] = self.idle
            for _ in range(3 * self.bit):
                await RisingEdge(self.dut.clk)

    def write(self, data):
        """Queue one frame to send to the chip: the sync bytes (0x80 each),
        `data` as the payload, the CRC tail; coded, stuffed and framed by
        the same definitions the receiver checks. The line idles at `idle`
        before and for three bit times after."""
        self.out_frames.append(list(data))

    async def _listen(self):
        while True:
            await RisingEdge(self.dut.clk)
            if self.bus.level(self.pad) != self.idle:
                await self._frame()

    def _crc_tail(self, bits):
        mask = (1 << self.width) - 1
        reg = mask if self.init_ones else 0
        for b in bits:
            top = (reg >> (self.width - 1)) & 1
            reg = (reg << 1) & mask
            if top ^ b:
                reg ^= self.poly & mask
        reg ^= mask
        return [(reg >> (self.width - 1 - i)) & 1 for i in range(self.width)]

    async def _frame(self):
        # This clock is the frame's first; record the line, then decode.
        need_bits = 8 * (self.sync + self.length) + self.width
        budget = need_bits + need_bits // max(self.stuff, 1) + 4      # stuffed bits included
        samples = [self.bus.level(self.pad)]
        for _ in range(budget * self.bit):
            await RisingEdge(self.dut.clk)
            samples.append(self.bus.level(self.pad))
        line = []
        for k in range(budget):
            if self.code == "manchester":
                h = self.bit // 2
                first, second = samples[k * self.bit + h // 2], samples[k * self.bit + h + h // 2]
                if first == second:
                    break                              # past the frame (idle) or a violation
                line.append(second)                    # low-high is 1
            else:
                line.append(samples[k * self.bit + self.bit // 2])
        if self.code == "nrzi":
            prev, raw = self.idle, []
            for v in line:
                raw.append(1 if v == prev else 0)
                prev = v
            line = raw
        bits, ones, i = [], 0, 0
        while i < len(line) and len(bits) < need_bits:
            b = line[i]
            i += 1
            bits.append(b)
            ones = ones + 1 if b else 0
            if self.stuff and ones == self.stuff:
                if i < len(line) and line[i] != 0:
                    self.problems.append("a stuffed bit was not 0")
                i += 1
                ones = 0
        if len(bits) < need_bits:
            self.problems.append(f"the frame ended after {len(bits)} of {need_bits} bits")
            await self._quiet()
            return
        data, tail = bits[:8 * (self.sync + self.length)], bits[8 * (self.sync + self.length):]
        if tail != self._crc_tail(data[8 * self.sync:]):
            self.problems.append("wrong CRC")
        else:
            words = [sum(data[8 * j + b] << b for b in range(8)) for j in range(self.sync + self.length)]
            self.received.extend(words[self.sync:])
        await self._quiet()

    async def _quiet(self):
        """Wait for the line to rest at idle for three bit times."""
        still = 0
        while still < 3 * self.bit:
            await RisingEdge(self.dut.clk)
            still = still + 1 if self.bus.level(self.pad) == self.idle else 0

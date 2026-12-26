"""Classical base-frame monitor through CRC sequence, with no bus driver."""
from cocotb.triggers import ClockCycles, RisingEdge


class CanProbe:
    def __init__(self, bus, dut, name, from_chip, bit):
        self.bus, self.dut, self.pad, self.period = bus, dut, from_chip, bit
        self.received, self.problems = [], []

    def tasks(self):
        return [self.listen()]

    async def listen(self):
        while True:
            await RisingEdge(self.dut.clk)
            if self.bus.level(self.pad):
                continue
            await ClockCycles(self.dut.clk, self.period // 2)
            bits, previous, run, length = [], None, 0, 34
            while len(bits) < length or run == 5:
                bit = self.bus.level(self.pad)
                if run == 5:
                    if bit == previous:
                        self.problems.append('missing complementary stuff bit')
                        return
                    run = 1
                else:
                    bits.append(bit)
                    run = run + 1 if bit == previous else 1
                    if len(bits) == 19:
                        dlc = integer(bits[15:])
                        if any(bits[12:15]) or dlc > 8:
                            self.problems.append('invalid base data frame')
                            return
                        length += 8 * dlc
                previous = bit
                await ClockCycles(self.dut.clk, self.period)
            # Polynomial division of the entire destuffed word, including FCS.
            remainder = integer(bits)
            while remainder.bit_length() >= 16:
                remainder ^= 0xC599 << (remainder.bit_length() - 16)
            if remainder:
                self.problems.append('CRC15 remainder %#x' % remainder)
                return
            self.received.extend([integer(bits[1:4]), integer(bits[4:12])])
            self.received.extend(integer(bits[i:i+8]) for i in range(19, length-15, 8))


def integer(bits):
    result = 0
    for bit in bits:
        result = 2 * result + bit
    return result

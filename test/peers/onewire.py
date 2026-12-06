"""A 1-Wire device (Maxim/Analog Devices) at overdrive speed, on one
open-drain pad, written from the bus timing in the DS2431 data sheet.

The device answers a reset pulse with a presence pulse, takes a ROM command
LSB first, and answers READ ROM (0x33) with its 64-bit ROM: family code,
48-bit serial number, CRC-8 (x^8 + x^5 + x^4 + 1), LSB first. It reads a
write slot by the length of the master's low pulse and answers a read slot
by holding the line low (a 0) or not (a 1) from the master's falling edge.

Overdrive timing used (us): a reset is a low of at least 48; the presence
pulse starts 3 after the line rises and lasts 10; a write-1 low lasts
under 2, a write-0 low 6 to 16; a 0 the device sends holds the line 4 from
the master's edge (the master samples within 2); read slots start at
least 6 apart. As a referee it records a
low pulse of any other length, and a command it does not know, as problems.

Not a fabric protocol: no program in the corpus maps it. The chip test
(test_chip.py chip_host_bitbang) drives it from the host, pad by pad, with
host_interface command 7.
"""

from cocotb.triggers import RisingEdge


def crc8(data):
    crc = 0
    for byte in data:
        for _ in range(8):
            mix = (crc ^ byte) & 1
            crc >>= 1
            if mix:
                crc ^= 0x8C
            byte >>= 1
    return crc


class OneWireDevice:
    RESET, PRESENCE_AT, PRESENCE = 48, 3, 10
    W1_MAX, W0_MIN, W0_MAX, HOLD0, SLOT_MIN = 2, 6, 16, 4, 6

    def __init__(self, bus, dut, name, pin, us, serial=(0x5A, 0x31, 0x07, 0xC4, 0x22, 0x9E), family=0x2D):
        self.bus, self.dut, self.name, self.pin, self.us = bus, dut, name, pin, us
        body = [family, *serial]
        self.rom = body + [crc8(body)]
        self.received, self.problems = [], []
        self.resets = self.reads = 0

    def tasks(self):
        return [self._run()]

    def _low(self, on):
        if on:
            self.bus.drive[(self.pin, self.name)] = 0
        else:
            self.bus.drive.pop((self.pin, self.name), None)

    async def _run(self):
        us = self.us
        state, bits, shift, out = 'idle', 0, 0, []
        clock, fell, release_at, presence_at, fell_last = 0, None, None, None, None
        prev = 1
        while True:
            await RisingEdge(self.dut.clk)
            clock += 1
            if release_at is not None and clock >= release_at:
                self._low(False)
                release_at = None
            if presence_at is not None and clock >= presence_at:
                self._low(True)
                release_at, presence_at = clock + self.PRESENCE * us, None
            ours = (self.pin, self.name) in self.bus.drive
            level = self.bus.level(self.pin)
            if prev and not level and not ours:          # the master's falling edge
                fell = clock
                if state == 'send':
                    if fell_last is not None and clock - fell_last < self.SLOT_MIN * us:
                        self.problems.append(f'read slot {(clock - fell_last) / us:.2f} us after the last '
                                             f'(at least {self.SLOT_MIN})')
                    fell_last = clock
                    bit = out.pop(0)
                    if not bit:
                        self._low(True)
                        release_at = clock + self.HOLD0 * us
                    if not out:
                        state = 'idle'
                        self.reads += 1
            elif not prev and level and fell is not None:  # the line rises: a low pulse ends
                low = (clock - fell) / us
                fell = None
                if low >= self.RESET:
                    self.resets += 1
                    state, bits, shift = 'command', 0, 0
                    presence_at = clock + self.PRESENCE_AT * us
                elif state == 'command':
                    if low < self.W1_MAX:
                        bit = 1
                    elif self.W0_MIN <= low <= self.W0_MAX:
                        bit = 0
                    else:
                        self.problems.append(f'write slot low for {low:.2f} us (1: < {self.W1_MAX}, '
                                             f'0: {self.W0_MIN}-{self.W0_MAX})')
                        bit = None
                    if bit is not None:
                        shift |= bit << bits
                        bits += 1
                        if bits == 8:
                            self.received.append(shift)
                            if shift == 0x33:
                                state, out = 'send', [b >> i & 1 for b in self.rom for i in range(8)]
                            else:
                                self.problems.append(f'unknown ROM command 0x{shift:02X}')
                                state = 'idle'
                elif state == 'idle' and low > self.W0_MAX:
                    self.problems.append(f'low pulse of {low:.2f} us: neither a slot nor a reset')
            prev = level

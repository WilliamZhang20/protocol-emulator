"""I3C SDR controller peer for ENTDAA and private writes to one target."""

import os

from cocotb.triggers import ClockCycles, RisingEdge


class I3cController:
    def __init__(self, bus, dut, name, scl, sda, half=12, hold=2,
                 assigned_address=0x22, request=None, payload_half=None, private_sdr=False, write_half=None,
                 continuous=False, bad_assignment=False, corrupt_word=0):
        if half <= hold or hold < 1:
            raise ValueError("I3C controller: require 1 <= hold < half")
        self.bus, self.dut, self.name = bus, dut, name
        self.scl, self.sda, self.half, self.hold = scl, sda, half, hold
        if payload_half is not None and payload_half < 2:
            raise ValueError("I3C controller: payload_half must be at least two cycles")
        if write_half is not None and write_half < 2:
            raise ValueError("write_half must be at least two cycles")
        self.write_half = write_half
        self.corrupt_word = corrupt_word
        self.word_count = 0
        self._phase = -1
        self.payload_half = payload_half
        self.private_sdr = private_sdr
        self.continuous = continuous
        self.bad_assignment = bad_assignment
        if bad_assignment and not continuous:
            raise ValueError('bad assignment requires continuous DAA')
        self.assigned_address = assigned_address
        self.request = request
        self.identity, self.acknowledgements, self.problems = [], [], []
        self.queue, self.received = [], []
        self.read_trace = []
        self.starts = self.repeated_starts = 0

    def _extra(self):
        # 12 MHz on a 50 MHz clock takes 25 cycles per 12 half-bits.
        # Vary the position of the extra cycle without moving the sample.

        if self.half != 2 or self._phase < 0:
            return 0
        self._phase = (self._phase+1)%12
        return int(self._phase == 0)

    def tasks(self):
        return [self._run()]

    def write(self, data):
        """Queue a private-write transaction encoded as address byte + data."""
        self.queue.append(list(data))

    def _drive(self, pin, level):
        key = (pin, self.name)
        if level:
            self.bus.drive.pop(key, None)
        else:
            self.bus.drive[key] = 0

    async def _high(self):
        self._drive(self.scl, 1)
        if self.private_sdr and not self.bus.level(self.scl):
            self.problems.append("SCL stretched during fixed-rate SDR test")
        while not self.bus.level(self.scl):
            await RisingEdge(self.dut.clk)

    async def _bit(self, level, *, check_edge=False):
        await ClockCycles(self.dut.clk, self.hold)
        self._drive(self.sda, level)
        await ClockCycles(self.dut.clk, self.half - self.hold + self._extra())
        at_rise = self.bus.level(self.sda) if check_edge else None
        await self._high()
        await ClockCycles(self.dut.clk, self.half // 2)
        value = self.bus.level(self.sda)
        if check_edge and at_rise != value:
            self.problems.append('SDA changed after the ACK or T-bit sampling edge')
        await ClockCycles(self.dut.clk, self.half - self.half // 2 + self._extra())
        self._drive(self.scl, 0)
        return value

    async def _start(self, repeated=False):
        if repeated:
            self.repeated_starts += 1
            await ClockCycles(self.dut.clk, self.hold)
            self._drive(self.sda, 1)
            await ClockCycles(self.dut.clk, self.half - self.hold + self._extra())
        else:
            self.starts += 1
        self._drive(self.scl, 1)
        await self._high()
        await ClockCycles(self.dut.clk, self.half)
        self._drive(self.sda, 0)
        await ClockCycles(self.dut.clk, self.half)
        self._drive(self.scl, 0)

    async def _stop(self):
        self._drive(self.sda, 0)
        await ClockCycles(self.dut.clk, self.hold)
        await self._high()
        await ClockCycles(self.dut.clk, self.half)
        self._drive(self.sda, 1)
        await ClockCycles(self.dut.clk, self.half)

    async def _send(self, value):
        for bit in range(7, -1, -1):
            await self._bit((value >> bit) & 1)
        ack = await self._bit(1, check_edge=self.private_sdr)
        self.acknowledgements.append(ack == 0)
        return ack == 0

    async def _private_write(self, value):
        # The controller owns the entire word, including odd parity. A
        # wired-AND bus can hide contention even when the data looks right.
        self.word_count += 1
        for index in range(8, -1, -1):
            bit = (value >> (index - 1)) & 1 if index else 1 ^ (value.bit_count() & 1)
            if index == 0 and self.word_count == self.corrupt_word:
                bit ^= 1
            await ClockCycles(self.dut.clk, self.hold)
            if self.bus.chip_driven(self.sda):
                self.problems.append(f'target still drives SDA at private write takeover, bit {index}')
            self.bus.drive[self.sda, self.name] = bit
            await ClockCycles(self.dut.clk, self.half - self.hold + self._extra())
            await self._high()
            await ClockCycles(self.dut.clk, self.half // 2)
            if self.bus.chip_driven(self.sda):
                slot = 'parity' if not index else f'data bit {index - 1}'
                self.problems.append(f'target drives SDA during controller {slot} of 0x{value:02x}')
            await ClockCycles(self.dut.clk, self.half - self.half // 2 + self._extra())
            self._drive(self.scl, 0)

    async def _read_byte(self, ack, private=False):
        value = 0
        for _ in range(8):
            # SCL low for `half` clocks with SDA released `hold` in, as _bit
            # does: releasing SDA in the clock SCL rises gives the target no
            # setup and, after an acknowledge, reads as SDA rising with SCL
            # high (a STOP).
            await ClockCycles(self.dut.clk, self.hold)
            self._drive(self.sda, 1)
            await ClockCycles(self.dut.clk, self.half - self.hold + self._extra())
            if private:
                at_rise = self.bus.level(self.sda)
                if not self.bus.chip_driven(self.sda):
                    self.problems.append('target released SDA at the private read sampling edge')
            await self._high()
            await ClockCycles(self.dut.clk, self.half // 2)
            if private and (not self.bus.chip_driven(self.sda) or at_rise != self.bus.level(self.sda)):
                self.problems.append('target changed or released SDA during push-pull read data')
            value = (value << 1) | self.bus.level(self.sda)
            self.read_trace.append(self.bus.level(self.sda))
            await ClockCycles(self.dut.clk, self.half - self.half // 2 + self._extra())
            self._drive(self.scl, 0)
        if private:
            # The test arms the exact response length. Expect the target
            # to terminate it by sending a low final T-bit.
            more = await self._bit(1, check_edge=True)
            if more != int(ack):
                self.problems.append(f'read T-bit {more}, expected {int(ack)}')
        else:
            await self._bit(0 if ack else 1)
        return value

    async def entdaa(self, bad_address_parity=False, nack_identity_at=None):
        """Issue ENTDAA; return identity bytes read from the single target."""
        self._drive(self.scl, 1)
        self._drive(self.sda, 1)
        await ClockCycles(self.dut.clk, self.half)
        await self._start()
        await self._send(0xFC)  # 0x7e write
        if self.continuous:
            await self._private_write(0x07)  # CCC and odd parity, no target ACK
        else:
            await self._send(0x07)  # legacy ACK-slot model
        await self._start(repeated=True)
        await self._send(0xFD)  # 0x7e read
        for index in range(8):
            if self.continuous:
                value = 0
                for _ in range(8):
                    bit = await self._bit(1, check_edge=True)
                    if bit and self.bus.chip_driven(self.sda):
                        self.problems.append('target actively drives high during arbitration')
                    value = (value << 1) | bit
                self.identity.append(value)
                continue
            ack = index != nack_identity_at and index != 7
            self.identity.append(await self._read_byte(ack))
            if not ack and index != 7:
                await self._stop()
                return self.identity
        addr = self.assigned_address
        parity = 1 ^ (addr.bit_count() & 1)
        if bad_address_parity or self.bad_assignment:
            parity ^= 1
        await self._send((addr << 1) | parity)
        await self._stop()
        return self.identity

    async def _wait_target_request(self):
        if self.request is None:
            raise AssertionError("I3C request test needs the target request pin")
        self._drive(self.scl, 1)
        self._drive(self.sda, 1)
        self._drive(self.request, 0)
        for elapsed in range(25000):   # 200 us tIDLE plus start allowance at 50 MHz
            if self.bus.level(self.scl) and not self.bus.level(self.sda):
                if elapsed < 10000:
                    raise AssertionError('request before 200 us of idle at 50 MHz')
                return
            await ClockCycles(self.dut.clk, 1)
        self._drive(self.request, 1)
        raise AssertionError("target did not issue an IBI / Hot-Join request")

    async def ibi(self):
        """Trigger an IBI, ACK its dynamic address, then check its push-pull MDB and final low T-bit."""
        await self._wait_target_request()
        self._drive(self.scl, 0)       # acknowledge target's start request
        await ClockCycles(self.dut.clk, self.hold)
        address = await self._read_byte(ack=True)
        mdb = await self._read_byte(ack=False, private=True)
        await self._stop()
        self._drive(self.request, 1)
        expected = (self.assigned_address << 1) | 1
        if address != expected:
            self.problems.append(f"IBI address 0x{address:02x}, expected 0x{expected:02x}")
        return [address, mdb]

    async def hotjoin(self):
        """Trigger Hot-Join and ACK its reserved 0x02/W address byte."""
        await self._wait_target_request()
        self._drive(self.scl, 0)
        await ClockCycles(self.dut.clk, self.hold)
        address = await self._read_byte(ack=True)
        await self._stop()
        self._drive(self.request, 1)
        if address != 0x04:
            self.problems.append(f"Hot-Join address 0x{address:02x}, expected 0x04")
        return [address]

    async def private_write(self, data):
        await self._start()
        await self._send((self.assigned_address << 1) | 0)
        for value in data:
            await self._send(value)
        await self._stop()

    async def _run(self):
        self._drive(self.scl, 1)
        self._drive(self.sda, 1)
        await ClockCycles(self.dut.clk, self.half)
        while True:
            if not self.queue:
                await RisingEdge(self.dut.clk)
                continue
            await self._start()
            while self.queue:
                message = self.queue.pop(0)
                # Only private data changes rate. ENTDAA, address, START
                # and STOP use the original timing even on a NACK.
                address_timing = self.half, self.hold
                for index, value in enumerate(message):
                    if index and self.private_sdr:
                        await self._private_write(value)
                        # Preserve the plan's per-byte status slots. Zero
                        # means no contention, not a data ACK on the wire.
                        self.received.append(int(bool(self.problems)))
                        continue
                    acknowledged = await self._send(value)
                    self.received.append(0 if acknowledged else 1)
                    if not acknowledged:
                        break
                    data_half = self.payload_half if value & 1 else self.write_half or self.payload_half
                    if index == 0 and data_half is not None:
                        self._phase = int(os.environ.get("I3C_OFFSET", "-1"))
                        self.half = data_half
                        self.hold = max(1, self.half // 4)
                    if index == 0 and value & 1:
                        count = max(0, len(message) - 1)
                        for byte_index in range(count):
                            value = await self._read_byte(byte_index + 1 < count, private=self.private_sdr)
                            self.received.append(value)
                        break
                self.half, self.hold = address_timing
                if not self.queue:
                    break
                await self._start(repeated=True)
            await self._stop()

    async def enter_daa_mode(self):
        self._drive(self.scl, 1)
        self._drive(self.sda, 1)
        await ClockCycles(self.dut.clk, self.half)
        await self._start()
        await self._send(0xFC)
        ccc_ack = await self._send(0x07)
        return ccc_ack

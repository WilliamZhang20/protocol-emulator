"""I3C SDR controller peer for ENTDAA and private writes to one target."""

from cocotb.triggers import ClockCycles, RisingEdge


class I3cController:
    def __init__(self, bus, dut, name, scl, sda, half=12, hold=2,
                 assigned_address=0x22, request=None):
        if half <= hold or hold < 1:
            raise ValueError("I3C controller: require 1 <= hold < half")
        self.bus, self.dut, self.name = bus, dut, name
        self.scl, self.sda, self.half, self.hold = scl, sda, half, hold
        self.assigned_address = assigned_address
        self.request = request
        self.identity, self.acknowledgements, self.problems = [], [], []
        self.queue, self.received = [], []
        self.read_trace = []
        self.starts = self.repeated_starts = 0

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
        while not self.bus.level(self.scl):
            await RisingEdge(self.dut.clk)

    async def _bit(self, level):
        await ClockCycles(self.dut.clk, self.hold)
        self._drive(self.sda, level)
        await ClockCycles(self.dut.clk, self.half - self.hold)
        await self._high()
        await ClockCycles(self.dut.clk, self.half // 2)
        value = self.bus.level(self.sda)
        await ClockCycles(self.dut.clk, self.half - self.half // 2)
        self._drive(self.scl, 0)
        return value

    async def _start(self, repeated=False):
        if repeated:
            self.repeated_starts += 1
            await ClockCycles(self.dut.clk, self.hold)
            self._drive(self.sda, 1)
            await ClockCycles(self.dut.clk, self.half - self.hold)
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
        ack = await self._bit(1)
        self.acknowledgements.append(ack == 0)
        return ack == 0

    async def _read_byte(self, ack):
        value = 0
        for _ in range(8):
            # SCL low for `half` clocks with SDA released `hold` in, as _bit
            # does: releasing SDA in the clock SCL rises gives the target no
            # setup and, after an acknowledge, reads as SDA rising with SCL
            # high (a STOP).
            await ClockCycles(self.dut.clk, self.hold)
            self._drive(self.sda, 1)
            await ClockCycles(self.dut.clk, self.half - self.hold)
            await self._high()
            await ClockCycles(self.dut.clk, self.half // 2)
            value = (value << 1) | self.bus.level(self.sda)
            self.read_trace.append(self.bus.level(self.sda))
            await ClockCycles(self.dut.clk, self.half - self.half // 2)
            self._drive(self.scl, 0)
        await self._bit(0 if ack else 1)
        return value

    async def entdaa(self, bad_address_parity=False, nack_identity_at=None):
        """Issue ENTDAA; return identity bytes read from the single target."""
        self._drive(self.scl, 1)
        self._drive(self.sda, 1)
        await ClockCycles(self.dut.clk, self.half)
        await self._start()
        await self._send(0xFC)  # 0x7e write
        await self._send(0x07)  # ENTDAA CCC; T=0 for this value
        await self._start(repeated=True)
        await self._send(0xFD)  # 0x7e read
        for index in range(8):
            ack = index != nack_identity_at and index != 7
            self.identity.append(await self._read_byte(ack))
            if not ack and index != 7:
                await self._stop()
                return self.identity
        addr = self.assigned_address
        parity = addr.bit_count() & 1
        if bad_address_parity:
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
        for _ in range(25000):   # 200 us tIDLE plus start allowance at 50 MHz
            if self.bus.level(self.scl) and not self.bus.level(self.sda):
                return
            await ClockCycles(self.dut.clk, 1)
        self._drive(self.request, 1)
        raise AssertionError("target did not issue an IBI / Hot-Join request")

    async def ibi(self):
        """Trigger an IBI, ACK its dynamic address, then NACK its MDB."""
        await self._wait_target_request()
        self._drive(self.scl, 0)       # acknowledge target's start request
        await ClockCycles(self.dut.clk, self.hold)
        address = await self._read_byte(ack=True)
        mdb = await self._read_byte(ack=False)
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
                for index, value in enumerate(message):
                    acknowledged = await self._send(value)
                    self.received.append(0 if acknowledged else 1)
                    if not acknowledged:
                        break
                    if index == 0 and value & 1:
                        count = max(0, len(message) - 1)
                        for byte_index in range(count):
                            value = await self._read_byte(byte_index + 1 < count)
                            self.received.append(value)
                        break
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

"""Independent digital 10BASE-T observer at 40 MHz.

No RTL configuration knowledge: decode differential Manchester cells, then
check preamble, CRC32 via zlib, link-pulse timing and frame-end idle. This
is not an analog PHY model or collision/auto-negotiation implementation.
"""
import zlib
from cocotb.triggers import FallingEdge, RisingEdge
from cocotb.utils import get_sim_time


class EthernetLink:
    def __init__(self, bus, dut, name, positive, negative, frames=1, pulses=3, pulse_period=640000):
        if frames < 1 or pulses < 0 or pulse_period < 1:
            raise ValueError("expected positive frame count/period and nonnegative pulse count")
        self.bus, self.dut, self.name = bus, dut, name
        self.positive, self.negative = positive, negative
        self.expected_frames, self.expected_pulses = frames, pulses
        self.pulse_period = pulse_period
        self.received, self.problems = [], []
        self.frames, self.pulses, self.last_pulse = 0, 0, None

    def tasks(self):
        return [self.run()]

    def write(self, data):
        self.problems.append("this peer only observes transmit waveforms")

    def finish(self):
        if (self.frames, self.pulses) != (self.expected_frames, self.expected_pulses):
            self.problems.append(f"expected {self.expected_frames} frames/{self.expected_pulses} link pulses, got {self.frames}/{self.pulses}")

    def decode(self, states, start):
        if states == [(1, 0)] * 4:
            self.pulses += 1
            if self.last_pulse is not None and start - self.last_pulse != self.pulse_period:
                self.problems.append(f"link pulses were {start - self.last_pulse} clocks apart, expected {self.pulse_period}")
            self.last_pulse = start
            return
        if len(states) < (8 + 60 + 4) * 32 + 12:
            self.problems.append(f"short or malformed link pulse/frame ({len(states)} clocks)")
            return
        body, idle = states[:-12], states[-12:]
        if idle != [(1, 0)] * 12 or len(body) % 32:
            self.problems.append(f"frame has wrong length or TP_IDL: {len(states)} clocks (expected whole bytes plus 12 idle clocks)")
            return
        bits = []
        for i in range(0, len(body), 4):
            first, second = body[i:i+2], body[i+2:i+4]
            if len(set(first)) != 1 or len(set(second)) != 1 or first[0] not in ((1, 0), (0, 1)) or second[0] != first[0][::-1]:
                self.problems.append(f"invalid Manchester half bit at clock {i}")
                return
            bits.append(int(second[0] == (1, 0)))
        data = bytes(sum(bits[i+j] << j for j in range(8)) for i in range(0, len(bits), 8))
        if data[:8] != bytes([0x55] * 7 + [0xD5]):
            self.problems.append(f"bad preamble/SFD: {data[:8].hex()}")
            return
        frame, check = data[8:-4], data[-4:]
        if check != zlib.crc32(frame).to_bytes(4, "little"):
            self.problems.append(f"bad Ethernet FCS: {check.hex()}")
            return
        self.frames += 1
        self.received.extend(frame)

    async def run(self):
        states, cycle, start = [], 0, 0
        previous_time = None
        while True:
            await RisingEdge(self.dut.clk)
            now = get_sim_time("ps")
            if previous_time is not None and now - previous_time != 25000:
                self.problems.append("10BASE-T observer requires a 40 MHz core clock")
                return
            previous_time = now
            cycle += 1
            driven = self.bus.driven(self.positive) and self.bus.driven(self.negative)
            state = (self.bus.level(self.positive), self.bus.level(self.negative)) if driven else (0, 0)
            if state == (0, 0):
                if states:
                    self.decode(states, start)
                    states = []
            else:
                if not states:
                    start = cycle
                states.append(state)
                if len(states) > 60000:
                    self.problems.append("transmitter never returned to idle")
                    return


class EthernetStation:
    """A 10BASE-T station that sends frames to the chip, at 40 or 50 MHz.
    `write(frame)` queues a frame (destination address to
    the end of the data): the station sends the preamble (seven 0x55), the
    SFD (0xD5), the frame and its FCS (CRC32, zlib's, least significant
    byte first), Manchester coded (IEEE 802.3: a 1 is low then high), then
    TP_IDL (high for 2.5 bit times) and idle, with the inter-frame gap
    (96 bit times) before the next. The pair is (positive, negative): high
    is (1, 0), low (0, 1), idle (0, 0); the station always drives it.
    `bad_fcs` sends every frame with its FCS inverted (a receiver must
    flag it). The chip may not drive the pair."""

    def __init__(self, bus, dut, name, positive, negative, bad_fcs=0, clock_mhz=40):
        self.clock_mhz = clock_mhz
        self.phase = 0
        self.bus, self.dut, self.name = bus, dut, name
        self.positive, self.negative = positive, negative
        self.bad_fcs = bad_fcs
        self.received, self.problems, self.outbox = [], [], []

    def tasks(self):
        return [self._send()]

    def write(self, data):
        frame = bytes(data)
        fcs = zlib.crc32(frame) ^ (0xFFFFFFFF if self.bad_fcs else 0)
        self.outbox.append(bytes([0x55] * 7 + [0xD5]) + frame + fcs.to_bytes(4, "little"))

    def _line(self, state):
        self.bus.drive[(self.positive, self.name)], self.bus.drive[(self.negative, self.name)] = state

    async def _hold(self, state, clocks):
        # Durations below are in 25 ns units. Preserve fractional clocks.
        clocks, self.phase = divmod(clocks * self.clock_mhz + self.phase, 40)
        await self._drive_clocks(state, clocks)

    async def _drive_clocks(self, state, clocks):
        self._line(state)
        for _ in range(clocks):
            await FallingEdge(self.dut.clk)
            if self.bus.chip_driven(self.positive) or self.bus.chip_driven(self.negative):
                self.problems.append("the chip drove the receive pair")

    async def _send(self):
        high, low, idle = (1, 0), (0, 1), (0, 0)
        self._line(idle)
        while True:
            if not self.outbox:
                await FallingEdge(self.dut.clk)
                continue
            wire = self.outbox.pop(0)
            for byte in wire:
                for i in range(8):
                    bit = byte >> i & 1
                    await self._hold(low if bit else high, 2)
                    await self._hold(high if bit else low, 2)
            await self._hold(high, 10)          # TP_IDL
            await self._hold(idle, 96 * 4)      # inter-frame gap

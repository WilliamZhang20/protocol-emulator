"""Single-target I3C SDR ENTDAA responder and minimal private-write model.

Models broadcast 0x7e/W + ENTDAA (0x07), repeated-start 0x7e/R, eight
open-drain identity bytes, and dynamic-address assignment. It intentionally
does not model T-bit timing, HDR, IBI, hot-join, or multi-target arbitration.
"""

from cocotb.triggers import RisingEdge
from peers.i3c_model import identity_bytes


class I3cTarget:
    def __init__(self, bus, dut, name, scl, sda, address=0x08,
                 registers=(), pid=0x123456789ABC, bcr=0x00, dcr=0x00):
        if not 0x08 <= address <= 0x77:
            raise ValueError("I3C dynamic address must be in 0x08..0x77")
        self.bus, self.dut, self.name = bus, dut, name
        self.scl, self.sda = scl, sda
        self.requested_address = address
        self.dynamic_address = None
        self.identity = list(identity_bytes(pid, bcr, dcr))
        self.registers = list(registers)
        self.received, self.problems = [], []
        self.events = []
        self.tx_trace = []
        self.phase_trace = []
        self.daa, self.phase = False, "idle"

    def tasks(self):
        return [self._run()]

    def write(self, data):
        self.registers.extend(data)

    def _sda(self, level):
        key = (self.sda, self.name)
        if level in (None, 1):
            self.bus.drive.pop(key, None)
        else:
            self.bus.drive[key] = 0

    async def _run(self):
        phase, byte, nbits = "idle", 0, 0
        after_ack = None
        tx_byte, tx_bit = 0, 0
        await RisingEdge(self.dut.clk)
        old_scl, old_sda = self.bus.level(self.scl), self.bus.level(self.sda)
        while True:
            await RisingEdge(self.dut.clk)
            scl, sda = self.bus.level(self.scl), self.bus.level(self.sda)
            start = scl and old_scl and old_sda and not sda
            stop = scl and old_scl and not old_sda and sda
            if start:
                phase, byte, nbits = "address", 0, 0
                self._sda(None)
            elif stop:
                phase = "idle"
                self._sda(None)
            elif scl and not old_scl:
                if phase in ("address", "ccc", "assign", "write"):
                    byte = ((byte << 1) | sda) & 0xFF
                    nbits += 1
                elif phase == "ack":
                    phase = after_ack
                    after_ack = None
                    byte = nbits = 0
                    # Keep ACK asserted for its full high phase; release only
                    # after the controller has sampled it and SCL falls.
                    self.release_ack = True
                elif phase == "identity":
                    tx_bit += 1
                elif phase == "identity_start":
                    phase = "identity"
                elif phase == "identity_ack":
                    self.pending_nack = bool(sda)
                    self.phase_trace.append(("ack_sample", sda, tx_byte, phase))
            elif not scl and old_scl:
                if getattr(self, "release_ack", False):
                    self._sda(None)
                    self.release_ack = False
                if phase in ("address", "ccc", "assign", "write") and nbits == 8:
                    value, nbits, byte = byte, 0, 0
                    if phase == "address":
                        addr, read = value >> 1, value & 1
                        self.events.append(("address", addr, read))
                        if addr == 0x7E and not read:
                            self._sda(0)
                            phase, after_ack = "ack", "ccc"
                        elif addr == 0x7E and read and self.daa:
                            self._sda(0)
                            tx_byte, tx_bit = 0, 0
                            phase, after_ack = "ack", "identity"
                        elif addr == self.dynamic_address and not read:
                            self._sda(0)
                            phase, after_ack = "ack", "write"
                        else:
                            self._sda(None)
                            phase = "idle"
                    elif phase == "ccc":
                        self.events.append(("ccc", value))
                        self.daa = value == 0x07
                        self._sda(0 if self.daa else None)
                        phase, after_ack = ("ack", "await_daa_start") if self.daa else ("idle", None)
                    elif phase == "assign":
                        address, parity = value >> 1, value & 1
                        if 0x08 <= address <= 0x77 and parity == (1 ^ (address.bit_count() & 1)):
                            self.dynamic_address = address
                            self.daa = False
                            self._sda(0)
                            phase, after_ack = "ack", "assigned"
                        else:
                            self.problems.append(f"invalid ENTDAA address byte 0x{value:02x}")
                            self._sda(None)
                            phase = "idle"
                    else:
                        self.received.append(value)
                        self._sda(0)
                        phase, after_ack = "ack", "write"
                elif phase == "identity":
                    drive_bit = tx_bit
                    if drive_bit < 8:
                        value = self.identity[tx_byte]
                        bit = (value >> (7 - drive_bit)) & 1
                        self.tx_trace.append((tx_byte, drive_bit, bit))
                        self._sda(bit)
                    elif drive_bit == 8:
                        self._sda(None)
                        phase = "identity_ack"
                    else:
                        self._sda(None)
                        phase = "identity_ack"
                elif phase == "identity_start":
                    value = self.identity[tx_byte]
                    bit = (value >> 7) & 1
                    self.tx_trace.append((tx_byte, 0, bit))
                    self._sda(bit)
                    tx_bit = 1
                    phase = "identity"
                elif phase == "identity_ack":
                    if getattr(self, "pending_nack", False):
                        self._sda(None)
                        phase = "assign" if tx_byte == len(self.identity) - 1 else "idle"
                        self.pending_nack = False
                        old_scl, old_sda = scl, sda
                        continue
                    tx_byte += 1
                    if tx_byte == len(self.identity):
                        self._sda(None)
                        phase = "assign"
                    else:
                        tx_bit = 0
                        value = self.identity[tx_byte]
                        bit = (value >> 7) & 1
                        self.tx_trace.append((tx_byte, 0, bit))
                        self._sda(bit)
                        phase = "identity"
                    self.phase_trace.append(("identity_fall", tx_byte, tx_bit, phase))
                elif phase == "identity_done":
                    self._sda(None)
                    phase = "idle"
            if phase == "await_daa_start" and start:
                phase, byte, nbits = "address", 0, 0
            old_scl, old_sda = scl, sda

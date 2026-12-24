"""Transaction-level I3C SDR ENTDAA helpers shared by tests and peers."""

from dataclasses import dataclass

def identity_bytes(pid, bcr, dcr):
    if not 0 <= pid < 1 << 48 or not 0 <= bcr <= 255 or not 0 <= dcr <= 255:
        raise ValueError("PID must be 48 bits; BCR and DCR must be 8 bits")
    return pid.to_bytes(6, "big") + bytes((bcr, dcr))


def address_byte(address):
    if not 0x08 <= address <= 0x77:
        raise ValueError(f"invalid I3C dynamic address 0x{address:02x}")
    return (address << 1) | (1 ^ (address.bit_count() & 1))


def decode_address_byte(value):
    """Validate the odd-parity ENTDAA address byte and return its address."""
    if not 0 <= value <= 0xFF:
        raise ValueError("ENTDAA address byte must be 8 bits")
    address, parity = value >> 1, value & 1
    if not 0x08 <= address <= 0x77:
        raise ValueError(f"invalid I3C dynamic address 0x{address:02x}")
    if parity != (1 ^ (address.bit_count() & 1)):
        raise ValueError(f"bad I3C address parity for 0x{address:02x}")
    return address


def arbitration_order(identities):
    """Targets win arbitration in ascending PID+BCR+DCR byte order."""
    values = [bytes(identity) for identity in identities]
    if any(len(value) != 8 for value in values):
        raise ValueError("ENTDAA identity must contain exactly 8 bytes")
    if len(set(values)) != len(values):
        raise ValueError("ENTDAA identities must be unique")
    return sorted(values)


@dataclass
class I3cDevice:
    pid: int
    bcr: int
    dcr: int
    dynamic_address: int | None = None

    def __post_init__(self):
        identity_bytes(self.pid, self.bcr, self.dcr)
        if self.dynamic_address is not None:
            address_byte(self.dynamic_address)

    @property
    def identity(self):
        return identity_bytes(self.pid, self.bcr, self.dcr)


def entdaa(devices, assignments):
    pending = arbitration_order(d.identity for d in devices if d.dynamic_address is None)
    if len(assignments) < len(pending):
        raise ValueError("one dynamic address is required for each unassigned target")
    by_identity = {d.identity: d for d in devices if d.dynamic_address is None}
    result = []
    used = {d.dynamic_address for d in devices if d.dynamic_address is not None}
    for identity, address in zip(pending, assignments):
        encoded = address_byte(address)
        if address in used:
            raise ValueError(f"dynamic address 0x{address:02x} is already assigned")
        used.add(address)
        by_identity[identity].dynamic_address = address
        result.append((identity, address, encoded))
    return result

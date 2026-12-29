"""Temporal PE registers in physical order, least significant field first."""
from collections import namedtuple

FIELDS = (
    ("pc", 2), ("work", 16), ("active", 1), ("level", 1), ("pulse", 4),
    ("rx_data", 16), ("rx_valid", 1), ("fault", 1), ("receive", 16),
    ("bits_left", 5), ("divider", 8), ("fmt", 16), ("lead", 1), ("started", 1),
    ("line", 1), ("ones", 3), ("entering", 1), ("late_bit", 1), ("late_end", 1),
    ("live", 16), ("serial_q", 1),
)
WIDTH = sum(width for _, width in FIELDS)
Registers = namedtuple("Registers", [key for key, _ in FIELDS])


def unpack(bits):
    values = []
    offset = 0
    for _, width in FIELDS:
        values.append(bits[offset] if width == 1 else bits[offset:offset+width])
        offset += width
    return Registers(*values)


def pack(state):
    bits = []
    for name, width in FIELDS:
        value = state[name]
        bits.extend([value] if width == 1 else list(value))
    return bits


class Updates:
    """Accumulate D inputs. Later enabled writes have priority on the same field."""

    def __init__(self, current, **defaults):
        self.values = current._asdict()
        self.values.update(defaults)

    def write(self, condition, **fields):
        for key, value in fields.items():
            self.values[key] = condition.ite(value, self.values[key])

    def assign(self, **fields):
        self.values.update(fields)

    def bits(self):
        return pack(self.values)

"""Register storage shared by clocked PEak models and their one-step adapters."""
from collections import namedtuple
from itertools import accumulate


def register(family, kind, current=None):
    """A model owns its register. A proof may supply an arbitrary Q instead."""
    return family.gen_attr_register(kind, 0)() if current is None else current


class Layout:
    """Named fields of a packed register, starting at the least significant bit."""

    def __init__(self, name, **widths):
        if not widths or any(width < 1 for width in widths.values()):
            raise ValueError(f"invalid register layout {name}")
        self.widths = widths
        self.fields = namedtuple(name, widths)
        self.offsets = dict(zip(widths, accumulate(widths.values(), initial=0)))
        self.width = sum(widths.values())

    def unpack(self, word):
        if len(word) != self.width:
            raise ValueError(f"expected {self.width} state bits, got {len(word)}")
        values = []
        for field, width in self.widths.items():
            i = self.offsets[field]
            values.append(word[i] if width == 1 else word[i:i+width])
        return self.fields(*values)

    def pack(self, **values):
        if values.keys() != self.widths.keys():
            raise ValueError(f"unexpected or missing fields: {values.keys() ^ self.widths.keys()}")
        bits = []
        for field, width in self.widths.items():
            value = values[field]
            if width == 1:
                bits.append(value)
            elif len(value) == width:
                bits.extend(value)
            else:
                raise ValueError(f"{field} must be {width} bits")
        return bits

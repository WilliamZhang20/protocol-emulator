"""Register storage shared by clocked PEak models and their one-step adapters."""
from collections import namedtuple


def register(family, kind, current=None):
    """A model owns its register. A proof may supply an arbitrary Q instead."""
    return family.gen_attr_register(kind, 0)() if current is None else current


class Layout:
    """Named fields of a packed register, starting at the least significant bit."""

    def __init__(self, name, **widths):
        self.fields = namedtuple(name, widths)
        self.indices = []
        self.width = 0
        for width in widths.values():
            start = self.width
            self.width += width
            self.indices.append(start if width == 1 else slice(start, self.width))

    def unpack(self, word):
        return self.fields(*(word[index] for index in self.indices))

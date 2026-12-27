"""Check every I/O configuration against pin levels, edges and host pulses."""
from pathlib import Path
import sys

from peak import family

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from architecture.interconnect.datapath import datapath


def check():
    py = family.PyFamily()
    event = datapath(py)()
    pins = py.BitVector[8]
    for field in range(1024):
        pin = 1 << (field & 7)
        qualifier = 1 << ((field >> 5) & 7)
        for sample in range(16):
            current = (pin if sample & 1 else 0) | (qualifier if sample & 2 else 0)
            prev, host = bool(sample & 4), bool(sample & 8)
            level = bool(current & pin)
            fired = (level, level and not prev, prev and not level, host)[field >> 3 & 3]
            qualified = not field & 256 or bool(current & qualifier) != bool(field & 512)
            got = event(pins(current), pins(pin if prev else 0), py.BitVector[10](field), py.Bit(host))
            assert int(got) == int(fired and qualified), (field, sample, got)
    print('Edge I/O passed 16384 input and configuration combinations')


if __name__ == '__main__':
    check()

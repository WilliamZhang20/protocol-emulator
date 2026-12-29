"""Encoding of temporal integrity instructions."""
from architecture.temporal_pe.isa import DEPTH

OPS = ("crc7", "crc16", "crc32", "split16", "xor8", "sum8", "parity", "custom32")
TABLE_OPS = OPS[:-1] + ("crc8",)
WIDTH = 11
STORE = DEPTH * WIDTH

"""Paired LUT30 instruction encoding. Bit zero is the low bit on every port."""
from typing import NamedTuple

# Pool positions are local to a LUT. The tile rotates the six ordinary sinks
# and four host flags before lookup. Feedback and the two extra sinks stay put.
POOL = ('in0', 'in1', 'in2', 'in3', 'in4', 'in5',
        'q0', 'q1', 'q2', 'q3', 'q4', 'q5', 'q6', 'q7',
        'h0', 'h1', 'h2', 'h3', 'in6', 'in7')
PIN_BANKS = (
    ('in1', 'q4', 'h3', 'in6'),                           # A, address bit 0
    ('in2', 'in4', 'q3', 'q5'),                           # B
    ('in3', 'in5', 'q0', 'q1', 'q2', 'q5', 'q7', 'h0'),  # C
    ('in0', 'q1', 'q4', 'q6', 'h0', 'h1', 'h2', 'in7'),  # D, address bit 3
)
BANKS = tuple(tuple(POOL.index(name) for name in bank) for bank in PIN_BANKS)
ENABLES = ('always', 'in0', 'in1', 'in2', 'in3', 'in4', 'in5', 'never')
TRUTH = slice(0, 16)
SELECTORS = (slice(16, 18), slice(18, 20), slice(20, 23), slice(23, 26))
ENABLE = slice(26, 29)
INITIAL = 29
LUT_BITS = INITIAL + 1
LUT_COUNT = 8
OUTPUT_BASE = LUT_COUNT * LUT_BITS
ADJACENT_BASE = OUTPUT_BASE + 4
ALT_ENABLE = ADJACENT_BASE + 4
WIDE_BIT = 343


class LutInstruction(NamedTuple):
    """A decoded instruction holds concrete bits, symbolic bits or Magma wires."""
    truth: object
    selectors: tuple
    enable: object
    initial: object


def decode(field):
    """Slice wires without inspecting their values, including in SMTFamily."""
    return LutInstruction(field[TRUTH], tuple(field[s] for s in SELECTORS),
                          field[ENABLE], field[INITIAL])

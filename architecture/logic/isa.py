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


def truth_table(function):
    """Evaluate a Boolean function in hardware address order, A through D."""
    table = 0
    for address in range(16):
        inputs = [(address >> i) & 1 for i in range(4)]
        value = function(*inputs)
        if value not in (0, 1):
            raise ValueError(f'expected one bit for inputs {inputs}')
        table |= value << address
    return table


def encode(truth, *, pins=None, enable='always', initial=0):
    """Assemble one LUT from local pin names. Enable names use the default bank. Tile bit 248 remaps in4 and in5."""
    if pins is None:
        pins = tuple(bank[0] for bank in PIN_BANKS)
    if len(pins) != 4 or not 0 <= truth < 1 << TRUTH.stop or initial not in (0, 1):
        raise ValueError('expected four pins, a 16-bit truth table and one initial bit')
    word = truth
    for bank, pin, field in zip(PIN_BANKS, pins, SELECTORS):
        if pin not in bank:
            raise ValueError(f'{pin} cannot drive this pin, choose from {bank}')
        word |= bank.index(pin) << field.start
    return word | (ENABLES.index(enable) << ENABLE.start) | (initial << INITIAL)


def assemble(words, *, upper_outputs=0, adjacent_outputs=0, alternate=False, wide=False):
    """Place up to eight LUTs in a tile. Omitted LUTs load and produce zero."""
    if not 0 <= adjacent_outputs < 16 or alternate not in (0, 1):
        raise ValueError('invalid adjacent outputs or enable bank')
    if len(words) > LUT_COUNT or not 0 <= upper_outputs < 16 or wide not in (0, 1):
        raise ValueError('invalid tile configuration')
    if any(not 0 <= word < 1 << LUT_BITS for word in words):
        raise ValueError('expected a 30-bit LUT instruction')
    return (sum(word << (LUT_BITS * k) for k, word in enumerate(words))
            | upper_outputs << OUTPUT_BASE | adjacent_outputs << ADJACENT_BASE
            | alternate << ALT_ENABLE | wide << WIDE_BIT)

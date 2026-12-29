"""Pack LUT test vectors in explicit physical slot order."""
from architecture.logic_pe.isa import (
    ADJACENT_BASE, ALT_ENABLE, ENABLE, ENABLES, INITIAL, LUT_BITS, LUT_COUNT,
    OUTPUT_BASE, PIN_BANKS, SELECTORS, TRUTH, WIDE_BIT,
)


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

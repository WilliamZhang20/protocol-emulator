"""GRID12 local programs. Four packed words occupy ten configuration bytes."""

OPS = ('WAIT', 'DELAY', 'COUNT', 'STREAK', 'CLOCK', 'TIMEOUT', 'SHIFT', 'XFER')
ROLES = {'T': OPS[:6], 'S': OPS}
WIDTH = 20
DEPTH = 4
# Fields run from LSB to MSB. These slices also index PEak bit vectors.
TAG, PARAM, FALSE_PC, TRUE_PC = (slice(i, i+2) for i in range(0, 8, 2))
PRED, STEP, START, OP = (slice(i, i+3) for i in range(8, WIDTH, 3))

WAIT, DELAY, COUNT, STREAK, CLOCK, TIMEOUT, SHIFT, XFER = range(len(OPS))


class SerialMode:
    """Format controls in the high byte of P2, indexed in the constants port."""
    VARIABLE_WIDTH = 40
    END_WORD = 41
    DELAY_SAMPLE = 42
    IMMEDIATE = 43
    STUFF = 44
    NRZI = 45
    MANCHESTER = 46
    CONTINUOUS = 47


class FrameFormat:
    """The selected operand is latched on frame admission."""
    LENGTH = slice(0, 5)
    OFFSET = 5
    LEAD = 6
    END_ON_SAMPLE = 7
    PERIOD = slice(8, 16)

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

"""Combinational submodules of the timer and serial PEs."""
from peak import Peak, family_closure


@family_closure
def line_step(family):
    Bit = family.Bit
    Runs = family.BitVector[3]
    Result = family.BitVector[6]

    class LineStep(Peak):
        def __call__(self, ones: Runs, line: Bit, din: Bit, tx: Bit,
                     rx: Bit, stuffing: Bit) -> Result:
            stuffed = stuffing & (ones == 6)
            symbol = rx.ite(~(line ^ din), tx)
            # Both directions consume a stuffed beat without advancing data.
            keep = symbol & ~stuffed
            count = (ones + Runs(1)) & Runs([keep] * 3)
            updated = rx.ite(din, line ^ ~keep)
            error = rx & stuffed & symbol
            return Result([stuffed, error, updated] + list(count))
    return LineStep


@family_closure
def timer_step(family):
    Word = family.BitVector[16]
    Wide = family.BitVector[17]
    Bit = family.Bit

    class TimerStep(Peak):
        def __call__(self, count: Word, phase: Word, period: Word, correct: Bit) -> Word:
            p = Wide(list(phase) + [Bit(0)])
            span = Wide(list(period) + [Bit(0)])
            midpoint = p + (span >> Wide(1))
            long = Wide(list(count) + [Bit(0)]).bvugt(midpoint)
            total = p + (span & Wide([long] * 17))
            clamp = Word([total[16]] * 16) | Word([total == 0] + [Bit(0)] * 15)
            corrected = Word(total[:16]) | clamp
            mask = Word([correct] * 16)
            return (mask & corrected) | (~mask & (count - Word(1)))
    return TimerStep


@family_closure
def frame_admission(family):
    Bit = family.Bit

    class FrameAdmission(Peak):
        def __call__(self, receive_only: Bit, valid: Bit, room: Bit) -> Bit:
            # SHIFT has independent capture and output registers. Only
            # completion consumes output space. XFER also consumes a TX word.
            return receive_only | (valid & room)
    return FrameAdmission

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
def frame_admission(family):
    Bit = family.Bit

    class FrameAdmission(Peak):
        def __call__(self, receive_only: Bit, valid: Bit, room: Bit) -> Bit:
            # SHIFT has independent capture and output registers. Only
            # completion consumes output space. XFER also consumes a TX word.
            return receive_only | (valid & room)
    return FrameAdmission

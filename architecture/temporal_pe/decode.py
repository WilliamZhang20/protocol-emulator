"""PEak event selection and conditional branch for one persistent operation."""
from peak import Peak, family_closure
from architecture.primitives.mux import select
from architecture.temporal_pe.isa import WIDTH, START, STEP, PRED, TRUE_PC, FALSE_PC, TAG, PARAM, OP


@family_closure
def phase_control(family):
    Bit = family.Bit
    Word = family.BitVector[WIDTH]
    Inputs = family.BitVector[6]
    Result = family.BitVector[14]

    class PhaseControl(Peak):
        def __call__(self, word: Word, events: Inputs) -> Result:
            lines = [Bit(0), Bit(1)] + list(events)
            launch = select(lines, word[START])
            advance = select(lines, word[STEP])
            predicate = select(lines, word[PRED])
            # Bit muxes keep the emitted RTL compatible with single-dimension Verilog readers.
            target = [predicate.ite(t, f) for t, f in zip(word[TRUE_PC], word[FALSE_PC])]
            tags = [word[TAG] == i for i in range(4)]
            return Result([launch, advance, predicate] + target + tags
                          + list(word[PARAM]) + list(word[OP]))
    return PhaseControl

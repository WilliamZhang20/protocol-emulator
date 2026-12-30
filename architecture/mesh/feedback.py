"""Registered tile feedback and sticky host observations."""
from peak import Peak, family_closure


@family_closure
def feedback(family):
    Bit = family.Bit
    Taps = family.BitVector[4]
    PC = family.BitVector[2]
    Result = family.BitVector[6]

    class Feedback(Peak):
        def __call__(self, enabled: Bit, clear: Bit, entry_only: Bit, use_tags: Bit,
                     active: Bit, pc: PC, pulse: Taps, taps: Taps, seen: Taps,
                     release_high: Bit, final_high: Bit, level: Bit) -> Result:
            busy = active & (~entry_only | (pc == 0))
            observed = use_tags.ite(pulse, taps)
            flags = (enabled & ~clear).ite(seen | observed, Taps(0))
            tap15 = release_high.ite(busy & ~final_high, pulse[0] & ~level)
            return Result([busy] + list(flags) + [tap15])
    return Feedback

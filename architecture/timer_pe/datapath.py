from peak import Peak, family_closure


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

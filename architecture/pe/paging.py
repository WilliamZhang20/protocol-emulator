"""Double-buffer two instructions in each half of the resident store."""
from peak import Peak, family_closure


@family_closure
def page_fence(family):
    Bit = family.Bit
    Byte, Result = family.BitVector[4], family.BitVector[7]

    class PageFence(Peak):
        def __call__(self, run: Bit, mode: Bit, half: Bit, owner: Bit, full: Bit,
                     strobe: Bit, offset: Byte) -> Result:
            # A taken cross-half branch retires normally. Until a complete
            # page arrives its destination decodes as WAIT never.
            live = run & mode
            crossed = half ^ owner
            consume = crossed & full
            upper = ~offset.bvult(Byte(5))
            accept = live & strobe & ~full & (upper ^ owner) & offset.bvult(Byte(10))
            final = accept & ((offset == 4) | (offset == 9))
            parked = live & crossed & ~full
            return Result([live & (owner ^ consume), live & ((full & ~consume) | final),
                           accept, live, owner, full, parked])
    return PageFence


@family_closure
def fetch_guard(family):
    Bit, Word = family.Bit, family.BitVector[20]

    class FetchGuard(Peak):
        def __call__(self, parked: Bit, raw: Word) -> Word:
            return parked.ite(Word(0), raw)
    return FetchGuard

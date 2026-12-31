"""Double-buffer two instructions in each half of the resident store."""
from peak import Peak, family_closure

from architecture.primitives.registers import register
from architecture.sequencer.isa import COUNT, DEPTH, OP, SHIFT, STREAK, WIDTH, XFER


@family_closure
def resident_pages(family):
    Bit = family.Bit
    State, Offset, Pins = [family.BitVector[n] for n in (2, 4, 5)]

    class ResidentPages(Peak):
        def __init__(self, current=None):
            self.state = register(family, State, current)

        def __call__(self, run: Bit, mode: Bit, half: Bit, strobe: Bit, offset: Offset) -> Pins:
            owner, full = self.state
            # A taken cross-half branch retires normally. Until a complete
            # page arrives its destination decodes as WAIT never.
            live = run & mode
            crossed = half ^ owner
            consume = crossed & full
            upper = ~offset.bvult(Offset(5))
            accept = live & strobe & ~full & (upper ^ owner) & offset.bvult(Offset(10))
            final = accept & ((offset == 4) | (offset == 9))
            parked = live & crossed & ~full
            self.state = State([live & (owner ^ consume), live & ((full & ~consume) | final)])
            return Pins([accept, live, owner, full, parked])
    return ResidentPages


@family_closure
def page_fence(family):
    Bit = family.Bit
    State, Offset, Result = [family.BitVector[n] for n in (2, 4, 7)]
    Pages = resident_pages(family)

    class PageFence(Peak):
        def __call__(self, run: Bit, mode: Bit, half: Bit, owner: Bit, full: Bit,
                     strobe: Bit, offset: Offset) -> Result:
            pages = Pages(State([owner, full]))
            pins = pages(run, mode, half, strobe, offset)
            return pages.state.concat(pins)
    return PageFence


@family_closure
def fetch_guard(family):
    Bit, Word = family.Bit, family.BitVector[20]

    class FetchGuard(Peak):
        def __call__(self, parked: Bit, raw: Word) -> Word:
            return parked.ite(Word(0), raw)
    return FetchGuard


@family_closure
def tap_classes(family):
    """Register the two mesh predicates alongside the destination PC."""
    Bit = family.Bit
    Program = family.BitVector[DEPTH * WIDTH]
    PC = Classes = family.BitVector[2]

    class TapClasses(Peak):
        def __call__(self, code: Program, mode: Bit, owner: Bit, full: Bit, pc: PC) -> Classes:
            visible = ~mode | full | (owner == pc[1])
            ops = [code[i * WIDTH:(i + 1) * WIDTH][OP] for i in range(DEPTH)]
            hi = pc[0].ite(ops[3], ops[2])
            lo = pc[0].ite(ops[1], ops[0])
            op = pc[1].ite(hi, lo)
            return Classes([visible & ((op == COUNT) | (op == STREAK)),
                            visible & ((op == SHIFT) | (op == XFER))])
    return TapClasses

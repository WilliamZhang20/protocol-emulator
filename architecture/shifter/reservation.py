"""Reserve the reader's head on launch. Only a successful transfer pops it."""

from peak import Peak, family_closure


@family_closure
def reservation(family):
    Bit = family.Bit
    Actions = family.BitVector[3]

    class Reservation(Peak):
        def __call__(self, enabled: Bit, valid: Bit, busy: Bit,
                     launch: Bit, retry: Bit, commit: Bit) -> Actions:
            available = enabled & valid & ~retry
            issue = available & ~busy & launch
            consume = available & busy & commit
            hold = available & busy & ~commit
            return Actions([issue, consume, issue | hold])

    return Reservation

"""Tile-local frame ownership and registered symbol position."""
from peak import Peak, family_closure


@family_closure
def reservation(family):
    """Keep the FIFO head through transmission or an external acknowledgement."""
    Bit, Result = family.Bit, family.BitVector[3]

    class Reservation(Peak):
        def __call__(self, enabled: Bit, defer: Bit, clear: Bit, commit: Bit,
                     held: Bit, valid: Bit, admit: Bit, auto_commit: Bit, last: Bit) -> Result:
            # TX finishes on the wire, independently of RX publication or overrun.
            defer = defer | auto_commit
            commit = auto_commit.ite(last & ~clear, commit)
            pending = defer & held
            present = valid & ~pending
            ready = defer.ite(enabled & pending & commit, admit)
            # An external acknowledgement wins over simultaneous deselection.
            keep = pending.ite(~commit, valid & admit)
            return Result([present, ready, enabled & defer & ~clear & keep])
    return Reservation


@family_closure
def position(family):
    """A level for one symbol, or drive until the trailing field starts."""
    Bit, Count = family.Bit, family.BitVector[5]

    class Position(Peak):
        def __call__(self, legacy: Bit, drive: Bit, busy: Bit, remaining: Count,
                     boundary: Count) -> Bit:
            selected = drive.ite(remaining.bvugt(boundary), remaining == boundary)
            return (boundary == 0).ite(legacy, busy & selected)
    return Position

"""One-entry host receive queue with bypass."""
from peak import Peak, family_closure


@family_closure
def host_capture(family):
    """Fall-through front register before the PE result register."""
    Bit = family.Bit
    Result = family.BitVector[3]

    class HostCapture(Peak):
        def __call__(self, enabled: Bit, host: Bit, held: Bit, valid: Bit, pop: Bit) -> Result:
            ready = ~held | pop
            # A pop of the bypassed word consumes it without buffering.
            capture = host & valid & ready & (held | ~pop)
            occupied = enabled & host & ((held & ~pop) | capture)
            return Result([ready, capture, occupied])
    return HostCapture

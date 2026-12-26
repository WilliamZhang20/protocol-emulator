"""Pad ownership at the chip boundary, before Tiny Tapeout pin packing."""
from peak import Peak, family_closure


@family_closure
def pads(family):
    Byte = family.BitVector[8]

    class Pads(Peak):
        def __call__(self, bb_oe: Byte, bb_od: Byte, bb_val: Byte,
                     pad_oe: Byte, pad_out: Byte) -> family.BitVector[16]:
            # A host-owned open-drain one releases the line, even if the
            # corresponding fabric driver would otherwise be enabled.
            host_drive = ~(bb_od & bb_val)
            enable = (bb_oe & host_drive) | (~bb_oe & pad_oe)
            data = (bb_oe & bb_val) | (~bb_oe & pad_out)
            return enable.concat(data)
    return Pads

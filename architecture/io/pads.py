"""Chip boundary. All port bundles are packed least-significant field first."""
from peak import Peak, family_closure


@family_closure
def reset_control(family):
    """Assert isolation directly. Release it only after both reset flops clear the host."""
    Bit, Control = family.Bit, family.BitVector[2]

    class ResetControl(Peak):
        def __call__(self, rst_n: Bit, ena: Bit, released: Bit) -> Control:
            selected = rst_n & ena
            return Control([selected, selected & released])
    return ResetControl


@family_closure
def chip_pads(family):
    Bit = family.Bit
    Nibble, Byte, Result = [family.BitVector[n] for n in (4, 8, 32)]

    class ChipPads(Peak):
        def __call__(self, active: Bit, narrow: Bit, ui: Byte, uio: Byte, data: Byte, half: Nibble,
                     host: Byte, drain: Byte, value: Byte, drive: Byte, output_bits: Byte) -> Result:
            enable = (host & (~drain | ~value)) | (~host & drive)
            levels = (host & value) | (~host & output_bits)
            split = ~enable | levels
            upper = narrow.ite(Nibble(ui[4:]), Nibble(15))
            pins = [uio[0]] + list(uio[5:]) + list(upper)
            read = narrow.ite(Byte(list(half) + list(split[4:])), data)
            def physical(bits):
                return [bits[0]] + [Bit(0)]*4 + list(bits[1:4])
            outputs = Result(pins + list(read) + physical(levels) + physical(enable))
            return active.ite(outputs, Result(pins + [Bit(0)]*24))
    return ChipPads

"""Chip boundary. All port bundles are packed least-significant field first."""
from peak import Peak, family_closure


@family_closure
def access(family):
    """The read response is reserved from grant through return."""
    Bit = family.Bit
    Addr, Result = family.BitVector[11], family.BitVector[13]

    class Access(Peak):
        def __call__(self, mem_req: Bit, mem_we: Bit, mem_addr: Addr,
                     code_req: Bit, code_wait: Bit, code_addr: Addr) -> Result:
            mem = [code_req | (mem_req & ~code_wait), mem_we & ~code_req]
            return Result(mem + list(code_req.ite(code_addr, mem_addr)))
    return Access


@family_closure
def chip_pads(family):
    Bit = family.Bit
    Nibble, Byte, Result = [family.BitVector[n] for n in (4, 8, 32)]

    class ChipPads(Peak):
        def __call__(self, narrow: Bit, ui: Byte, uio: Byte, data: Byte, half: Nibble,
                     host: Byte, drain: Byte, value: Byte, drive: Byte, output_bits: Byte) -> Result:
            enable = (host & (~drain | ~value)) | (~host & drive)
            levels = (host & value) | (~host & output_bits)
            split = ~enable | levels
            upper = narrow.ite(Nibble(ui[4:]), Nibble(15))
            pins = [uio[0]] + list(uio[5:]) + list(upper)
            read = narrow.ite(Byte(list(half) + list(split[4:])), data)
            def physical(bits):
                return [bits[0]] + [Bit(0)]*4 + list(bits[1:4])
            return Result(pins + list(read) + physical(levels) + physical(enable))
    return ChipPads

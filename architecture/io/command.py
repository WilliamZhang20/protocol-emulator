"""Host link. All operations use the address before post-increment."""
from peak import Peak, family_closure

from architecture.primitives.registers import Layout


LINK = Layout("Link", addr=16, req=1, we=1, wait=1, mem_addr=11, mem_data=8,
              read_data=8, hi=4, view=1, run=1, hold=1, narrow=1, pads=8)
BOX = Layout("Mailbox", pending=1, op=3, data=8, commit=1, cell=4, index=3,
             value=16, oe=8, od=8)
SYNC = Layout("Sync", first=1, second=1, previous=1, sample=8, pins=8)
DESCRIPTOR = Layout("Descriptor", base=11, length=11, done_s=1)


@family_closure
def command(family):
    Bit = family.Bit
    Op, Nibble, Byte, Addr, Wide, Word, Result = [
        family.BitVector[n] for n in (3, 4, 8, 11, 12, 16, LINK.width)]

    class Command(Peak):
        def __call__(self, rst_n: Bit, go: Bit, opcode: Op, data: Byte, addr: Word,
                     cfg_we: Bit, locked: Bit, base: Addr, length: Addr,
                     mem_req: Bit, mem_we: Bit, mem_wait: Bit, mem_ready: Bit,
                     mem_rvalid: Bit, mem_addr: Addr, mem_wdata: Byte,
                     mem_rdata: Byte, ctl_q: Byte, pins: Byte, read_data: Byte,
                     hi: Nibble, view: Bit, run: Bit, hold: Bit, narrow: Bit,
                     bb_val: Byte) -> Result:
            low, high = Word(list(data)+list(addr[8:])), Word(list(addr[:8])+list(data))
            region = Nibble(addr[12:])
            read, write = go & (opcode == 3), go & (opcode == 2)
            access = (read | write) & (region == 0)
            pos = (read | write).ite(addr + Word(1), addr)
            pos = (go & (opcode == 0)).ite(low, (go & (opcode == 1)).ite(high, pos))
            address = Addr(addr[:11])
            end = Wide(list(base)+[Bit(0)]) + Wide(list(length)+[Bit(0)])
            protected = locked & ~address.bvult(base) & Wide(list(address)+[Bit(0)]).bvult(end)
            grant = mem_req & mem_ready
            reply = mem_wait & mem_rvalid
            requested = access | (mem_req & ~grant)
            waiting = ~reply & grant.ite(~mem_we, mem_wait)
            store = access.ite(write & ~protected, mem_we)
            staged = access | cfg_we
            bus_addr = staged.ite(address, mem_addr)
            bus_data = staged.ite(data, mem_wdata)
            ctl = write & (region == 2)
            mode = ctl & (Byte(addr[:8]) == 0)
            ctrl = [mode.ite(data[i], old) for i, old in zip((0, 1, 3), (run, hold, narrow))]
            nibble = opcode == 6
            upper = go.ite(nibble.ite(Nibble(data[:4]), Nibble(0)), hi)
            bitbang = go & (opcode == 7)
            mask = Nibble(data[4:])
            mask = (mask == 0).ite(Nibble(15), mask)
            lower = (Nibble(bb_val[:4]) & ~mask) | (Nibble(data[:4]) & mask)
            pads = bitbang.ite(Byte(list(lower)+list(bb_val[4:])), bb_val)
            pads = (ctl & (Byte(addr[:8]) == 42)).ite(data, pads)
            value = reply.ite(mem_rdata, read_data)
            value = (read & ~access).ite((region == 2).ite(ctl_q, Byte(0)), value)
            value = bitbang.ite(pins, value)
            normal = Result(LINK.pack(
                addr=pos, req=requested, we=store, wait=waiting, mem_addr=bus_addr,
                mem_data=bus_data, read_data=value, hi=upper, view=go.ite(nibble, view),
                run=ctrl[0], hold=ctrl[1], narrow=ctrl[2], pads=pads))
            reset = (1 << LINK.offsets["hold"]) | (255 << LINK.offsets["pads"])
            return rst_n.ite(normal, Result(reset))
    return Command


@family_closure
def descriptor(family):
    Bit = family.Bit
    Byte, Addr, Result = [family.BitVector[n] for n in (8, 11, DESCRIPTOR.width)]

    class Descriptor(Peak):
        def __call__(self, rst_n: Bit, write: Bit, offset: Byte, data: Byte,
                     base: Addr, length: Addr, sticky: Bit, done: Bit,
                     start_offset: Byte) -> Result:
            def update(old, index):
                lo = Addr(list(data) + list(old[8:]))
                hi = Addr(list(old[:8]) + list(data[:3]))
                return (write & (offset == index)).ite(lo,
                       (write & (offset == index + Byte(1))).ite(hi, old))
            addr = update(base, start_offset - Byte(4))
            size = update(length, start_offset - Byte(2))
            flag = (sticky | done) & ~(write & (offset == start_offset))
            return rst_n.ite(Result(DESCRIPTOR.pack(base=addr, length=size, done_s=flag)), Result(0))
    return Descriptor


@family_closure
def mailbox(family):
    Bit = family.Bit
    Op, Cell, Byte, Word, Result = [family.BitVector[n] for n in (3, 4, 8, 16, BOX.width)]

    class Mailbox(Peak):
        def __call__(self, rst_n: Bit, stall: Bit, go: Bit, pend: Bit, op: Op,
                     p_op: Op, incoming: Byte, p_data: Byte, write: Bit, offset: Byte,
                     data: Byte, cell_id: Cell, index: Op, value: Word, oe: Byte,
                     od: Byte) -> Result:
            def hit(reg):
                return write & (offset == reg)
            ident = hit(24).ite(Cell(data[:4]), cell_id)
            port = hit(25).ite(Op(data[:3]), index)
            lo = hit(26).ite(data, Byte(value[:8]))
            hi = hit(27).ite(data, Byte(value[8:]))
            normal = Result(BOX.pack(
                pending=stall | (pend & ~go), op=stall.ite(op, p_op), data=stall.ite(incoming, p_data),
                commit=hit(27), cell=ident, index=port, value=lo.concat(hi),
                oe=hit(40).ite(data, oe), od=hit(41).ite(data, od)))
            return rst_n.ite(normal, Result(0))
    return Mailbox


@family_closure
def readback(family):
    Byte, Addr, Pair, Word, Flags = [family.BitVector[n] for n in (8, 11, 18, 16, 72)]

    class Readback(Peak):
        def __call__(self, offset: Byte, ctrl: Byte, status: Byte, status2: Byte,
                     packets: Byte, reader: Addr, length: Addr, writer: Addr,
                     capacity: Addr, written: Addr, reader2: Addr, length2: Addr,
                     writer2: Addr, capacity2: Addr, written2: Addr, pk_end: Addr,
                     pages: Pair, seen: Flags, cell_id: Byte, index: Byte,
                     value: Word, held: Word, full: Word, over: Word, oe: Byte,
                     od: Byte, pins: Byte, pads: Byte, rx: Byte) -> Byte:
            registers = {0: ctrl, 1: status, 7: packets, 0x45: status2,
                         0x18: cell_id, 0x19: index, 0x26: Byte(seen[64:]),
                         0x28: oe, 0x29: od, 0x2a: pads, 0x2b: pins}
            for i in range(8):
                registers[16+i] = Byte(seen[8*i:8*i+8])
            for base, word in [(2,reader), (4,length), (8,writer), (10,capacity),
                               (13,written), (26,value), (30,pk_end), (32,held),
                               (34,full), (36,over), (64,reader2), (66,length2),
                               (72,writer2), (74,capacity2), (77,written2),
                               (80,pages[:9]), (82,pages[9:])]:
                registers[base] = Byte(word[:8])
                registers[base+1] = Byte(list(word[8:])+[family.Bit(0)]*(16-len(word)))
            result = Byte(0)
            hit = family.Bit(0)
            for address, data in registers.items():
                selected = offset == address
                hit = hit | selected
                result = result | (data & Byte([selected]*8))
            return hit.ite(result, rx)
    return Readback


@family_closure
def param_stage(family):
    Bit, Word = family.Bit, family.BitVector[16]

    class ParamStage(Peak):
        def __call__(self, rst_n: Bit, bank: Bit, target: Bit, commit: Bit,
                     data: Word, held: Word) -> Word:
            load = commit & (bank == target)
            return rst_n.ite(load.ite(data, held), Word(0))
    return ParamStage

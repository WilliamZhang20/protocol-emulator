"""Host synchronizers, command buffering and memory transactions."""
from peak import Peak, family_closure

from architecture.io.command import command, descriptor, mailbox
from architecture.primitives.registers import Layout, register


LINK = Layout("Link", addr=16, req=1, we=1, wait=1, mem_addr=11, mem_data=8,
              read_data=8, hi=4, view=1, run=1, hold=1, narrow=1, pads=8)
BOX = Layout("Mailbox", pending=1, op=3, data=8, commit=1, cell=4, index=3,
             value=16, oe=8, od=8)
SYNC = Layout("Sync", first=1, second=1, previous=1, sample=8, pins=8)
WIDTH = LINK.width + BOX.width + SYNC.width


@family_closure
def host_link(family):
    Bit = family.Bit
    Op, Byte, Addr, Sync, Pins, State = [
        family.BitVector[n] for n in (3, 8, 11, SYNC.width, 14, WIDTH)]

    class HostLink(Peak):
        def __init__(self, current=None):
            self.state = register(family, State, current)
            self.execute = command(family)()
            self.buffer = mailbox(family)()

        def __call__(self, rst_n: Bit, strobe: Bit, pins: Byte, op: Op, data: Byte,
                     cfg_busy: Bit, staging: Bit, cfg_we: Bit, locked: Bit,
                     base: Addr, length: Addr, code_req: Bit, code_wait: Bit,
                     ready: Bit, valid: Bit, response: Byte, ctl: Byte) -> Pins:
            q = self.state
            link = LINK.unpack(q[:LINK.width])
            box = BOX.unpack(q[LINK.width:LINK.width + BOX.width])
            sync = SYNC.unpack(q[LINK.width + BOX.width:])
            edge = sync.second & ~sync.previous
            busy = link.req | link.wait | cfg_busy | code_wait | staging
            go = ~busy & (edge | box.pending)
            incoming = link.narrow.ite(data[:4].concat(link.hi), data)
            opcode = box.pending.ite(box.op, op)
            value = box.pending.ite(box.data, incoming)
            write = go & (opcode == 2) & (link.addr[12:] == 2)

            # Both updates see the old mailbox and the pre-increment address.
            next_link = self.execute(
                rst_n, go, opcode, value, link.addr, cfg_we, locked, base, length,
                link.req, link.we, link.wait, ready & ~code_wait & ~code_req,
                valid & ~code_wait, link.mem_addr, link.mem_data, response, ctl,
                sync.pins, link.read_data, link.hi, link.view, link.run, link.hold,
                link.narrow, link.pads)
            next_box = self.buffer(
                rst_n, edge & busy, go, box.pending, op, box.op, incoming, box.data,
                write, link.addr[:8], value, box.cell, box.index, box.value, box.oe, box.od)
            sampled = Sync([strobe, sync.first, sync.second] + list(pins) + list(sync.sample))
            next_sync = rst_n.ite(sampled, Sync(0xffff << 3))
            self.state = next_link.concat(next_box).concat(next_sync)
            return Pins([edge, go, write] + list(opcode) + list(value))
    return HostLink


@family_closure
def stream_descriptor(family):
    Bit = family.Bit
    Byte, State = family.BitVector[8], family.BitVector[23]

    class StreamDescriptor(Peak):
        def __init__(self, current=None):
            self.state = register(family, State, current)
            self.update = descriptor(family)()

        def __call__(self, rst_n: Bit, write: Bit, offset: Byte, data: Byte,
                     done: Bit, start_offset: Byte) -> State:
            q = self.state
            self.state = self.update(rst_n, write, offset, data, q[:11], q[11:22],
                                     q[22], done, start_offset)
            return q
    return StreamDescriptor


# Register boundaries for Magma and arbitrary-state proofs.
@family_closure
def link_step(family):
    Bit = family.Bit
    Op, Byte, Addr, State, Result = [family.BitVector[n] for n in (3, 8, 11, WIDTH, WIDTH + 14)]
    Link = host_link(family)

    class LinkStep(Peak):
        def __call__(self, rst_n: Bit, strobe: Bit, pins: Byte, op: Op, data: Byte,
                     cfg_busy: Bit, staging: Bit, cfg_we: Bit, locked: Bit,
                     base: Addr, length: Addr, code_req: Bit, code_wait: Bit,
                     ready: Bit, valid: Bit, response: Byte, ctl: Byte, current: State) -> Result:
            unit = Link(current)
            decoded = unit(rst_n, strobe, pins, op, data, cfg_busy, staging, cfg_we, locked,
                           base, length, code_req, code_wait, ready, valid, response, ctl)
            return unit.state.concat(decoded)
    return LinkStep


@family_closure
def descriptor_step(family):
    Bit = family.Bit
    Byte, State = family.BitVector[8], family.BitVector[23]
    Descriptor = stream_descriptor(family)

    class DescriptorStep(Peak):
        def __call__(self, rst_n: Bit, write: Bit, offset: Byte, data: Byte,
                     current: State, done: Bit, start_offset: Byte) -> State:
            unit = Descriptor(current)
            unit(rst_n, write, offset, data, done, start_offset)
            return unit.state
    return DescriptorStep

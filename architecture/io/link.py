"""Host synchronizers, command buffering and memory transactions."""
from peak import Peak, family_closure

from architecture.io.command import BOX, DESCRIPTOR, LINK, SYNC, command, descriptor, mailbox
from architecture.primitives.registers import register
from architecture.primitives.transition import state_step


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
            sampled = Sync(SYNC.pack(first=strobe, second=sync.first, previous=sync.second,
                                     sample=pins, pins=sync.sample))
            next_sync = rst_n.ite(sampled, Sync(0xffff << SYNC.offsets["sample"]))
            self.state = next_link.concat(next_box).concat(next_sync)
            return Pins([edge, go, write] + list(opcode) + list(value))
    return HostLink


@family_closure
def stream_descriptor(family):
    Bit = family.Bit
    Byte, State = family.BitVector[8], family.BitVector[DESCRIPTOR.width]

    class StreamDescriptor(Peak):
        def __init__(self, current=None):
            self.state = register(family, State, current)
            self.update = descriptor(family)()

        def __call__(self, rst_n: Bit, write: Bit, offset: Byte, data: Byte,
                     done: Bit, start_offset: Byte) -> State:
            current = self.state
            q = DESCRIPTOR.unpack(current)
            self.state = self.update(rst_n, write, offset, data, q.base, q.length,
                                     q.done_s, done, start_offset)
            return current
    return StreamDescriptor


link_step = state_step(host_link, WIDTH)
descriptor_step = state_step(stream_descriptor, DESCRIPTOR.width, before="done", state_only=True)

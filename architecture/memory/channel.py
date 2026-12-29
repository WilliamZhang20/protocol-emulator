"""Clocked DMA control. The byte RAM connects at the head and tail ports."""
from peak import Peak, family_closure

from architecture.memory.dma import transfer
from architecture.primitives.registers import Layout, register


def layout(compact):
    ptr, count = (1, 2) if compact else (11, 12)
    return Layout("ChannelState", address=11, remaining=11, active=1, done=1,
                  error=1, head=ptr, tail=ptr, count=count, inflight=count, bank=1)


def channel(read, compact=True):
    """GRID12 has two entries. Other depths use explicit ring pointers."""
    fields = layout(compact)

    @family_closure
    def engine(family):
        Bit = family.Bit
        Addr, Count = family.BitVector[11], family.BitVector[2 if compact else 12]
        State, Pins = family.BitVector[fields.width], family.BitVector[4 if compact else 14]

        class Channel(Peak):
            def __init__(self, current=None):
                self.state = register(family, State, current)
                self.descriptor = transfer(family)()

            @property
            def registers(self):
                return fields.unpack(self.state)

            def __call__(self, rst_n: Bit, enable: Bit, start: Bit, base: Addr,
                         length: Addr, depth: Count, ready: Bit, valid: Bit,
                         consume: Bit) -> Pins:
                q = self.registers
                address, remaining, active = q.address, q.remaining, q.active
                head, tail, count = q.head, q.tail, q.count
                inflight, bank = q.inflight, q.bank
                live = enable & active
                waiting = inflight != 0
                if read:
                    # Drain the previous bank before issuing across the boundary.
                    wide = family.BitVector[len(count) + 1]
                    used = wide(list(count) + [Bit(0)]) + wide(list(inflight) + [Bit(0)])
                    space = used.bvult(wide(list(depth) + [Bit(0)]))
                    request = live & (remaining != 0) & space & (~waiting | (address[10] == bank))
                    stream = live & (count != 0)
                    push, pop = active & valid, stream & consume
                else:
                    request = live & (count != 0)
                    pop = request & ready
                    stream = live & (remaining != 0) & (count.bvult(depth) | pop)
                    push = valid & stream

                issue = request & ready
                desc = self.descriptor(rst_n, enable, start, base, length, active,
                                       q.error, address, remaining, count == 0,
                                       waiting if read else Bit(0), issue if read else push, issue)
                clear = ~rst_n | ~enable | desc[25]

                def balance(old, add, remove):
                    return (add ^ remove).ite(add.ite(old + Count(1), old - Count(1)), old)

                if compact:
                    # With two entries occupancy parity selects the other slot.
                    slot = [head ^ count[0]]
                    pointers = [~clear & (head ^ pop), ~clear & (tail ^ push)]
                else:
                    last = Addr((depth - Count(1))[:11])

                    def advance(ptr, step):
                        moved = (ptr == last).ite(Addr(0), ptr + Addr(1))
                        return clear.ite(Addr(0), step.ite(moved, ptr))

                    slot = list(tail)
                    pointers = list(advance(head, pop)) + list(advance(tail, push))
                count_next = clear.ite(Count(0), balance(count, push, pop))
                if read:
                    # Responses may still arrive after software disarms a reader.
                    drain = valid & ~issue & (live | waiting)
                    inflight = rst_n.ite(balance(inflight, issue & ~push, drain), Count(0))
                    bank = rst_n & (issue & ~waiting).ite(address[10], bank)
                else:
                    inflight, bank = Count(0), Bit(0)

                self.state = State(list(desc[:25]) + pointers + list(count_next) +
                                   list(inflight) + [bank])
                return Pins([request, stream, push & ~clear] + slot)
        return Channel
    return engine


def channel_step(read, compact=True):
    model = channel(read, compact)
    width = layout(compact).width

    @family_closure
    def boundary(family):
        Bit = family.Bit
        Addr, Count = family.BitVector[11], family.BitVector[2 if compact else 12]
        State = family.BitVector[width]
        Result = family.BitVector[width + (4 if compact else 14)]
        Engine = model(family)

        class ChannelStep(Peak):
            def __call__(self, rst_n: Bit, enable: Bit, start: Bit, base: Addr,
                         length: Addr, depth: Count, ready: Bit, valid: Bit,
                         consume: Bit, current: State) -> Result:
                unit = Engine(current)
                pins = unit(rst_n, enable, start, base, length, depth, ready, valid, consume)
                return unit.state.concat(pins)
        return ChannelStep
    return boundary


reader_step = channel_step(True)
writer_step = channel_step(False)
reader_ring = channel_step(True, compact=False)
writer_ring = channel_step(False, compact=False)

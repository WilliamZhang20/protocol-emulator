"""DMA range ownership, retries and the completed packet queue."""
from peak import Peak, family_closure

from architecture.primitives.mux import select
from architecture.primitives.registers import register
from architecture.primitives.transition import state_step


@family_closure
def reader_events(family):
    """Capture local rising edges while a west reader descriptor is reserved."""
    Bit = family.Bit
    Pair, State, Route = [family.BitVector[n] for n in (2, 4, 5)]

    class ReaderEvents(Peak):
        def __init__(self, current=None):
            self.state = register(family, State, current)

        def __call__(self, run: Bit, route: Route, taps: State, reserved: Bit,
                     start: Bit, error: Bit, busy: Bit, available: Bit,
                     packet_commit: Bit, packet_retry: Bit) -> Pair:
            old_commit, old_retry, pending_commit, pending_retry = self.state
            commit = select(taps, route[:2])
            retry = select(taps, route[2:4])
            live = run & route[4]
            active = live & reserved & ~start & ~error
            accept = active & (pending_commit | (commit & ~old_commit))
            repeat = active & ~accept & (pending_retry | (retry & ~old_retry))
            wait = busy | available
            self.state = State([live & commit, live & retry, wait & accept, wait & repeat])
            local = Pair([accept & ~wait, repeat & ~wait])
            return route[4].ite(local, Pair([packet_commit, packet_retry]))

    return ReaderEvents


reader_event_step = state_step(reader_events, 4)


@family_closure
def ownership(family):
    Bit = family.Bit
    Addr, Result = family.BitVector[11], family.BitVector[3]

    class Ownership(Peak):
        def __call__(self, enabled: Bit, commit: Bit, error: Bit, lock: Bit,
                     reserved: Bit, start: Bit, retry: Bit, busy: Bit, available: Bit,
                     page_mode: Bit, arm: Bit, armed: Bit, base: Addr, length: Addr) -> Result:
            launch = start | (retry & reserved & ~busy & ~available)
            hold = enabled & ~commit & ~error & (reserved | (lock & start))
            valid = enabled & page_mode & arm.ite((base == 1536) & (length == 512), armed)
            return Result([launch, hold, valid])
    return Ownership


@family_closure
def packets(family):
    Bit = family.Bit
    Count, Addr, Entry, Queue, Result = [family.BitVector[n] for n in (3, 11, 12, 48, 66)]

    class Queue(Peak):
        def __call__(self, reset: Bit, accepted: Bit, boundary: Bit, blocked: Bit,
                     bad: Bit, pop: Bit, count: Count, overflow: Bit, total: Addr,
                     nonempty: Bit, closing: Bit, damaged: Bit, queue: Queue) -> Result:
            remove = pop & (count != 0)
            kept = remove.ite(count - Count(1), count)
            size = accepted.ite(total + Addr(1), total)
            ending = boundary | closing
            finish = ending & ~blocked & (accepted | nonempty)
            # A delimiter can carry a one-cycle CRC error while DMA stalls.
            damaged_next = (damaged | (bad & (accepted | ending))) & ~(ending & ~blocked)
            push = finish & ~kept[2]
            used = push.ite(kept + Count(1), kept)
            flags = [overflow | (finish & ~push), (nonempty | accepted) & ~finish,
                     ending & blocked, damaged_next]
            entry = Entry(list(size) + [damaged | bad])
            words = [Entry(queue[12*i:12*i+12]) for i in range(4)]
            slots = []
            for i, old in enumerate(words):
                after = words[min(i+1, 3)]
                if i == 0:
                    after = (count == 1).ite(Entry(0), after)
                value = (push & (kept == i)).ite(entry, remove.ite(after, old))
                slots.extend(reset.ite(old if i else Entry(0), value))
            state = list(used) + list(size) + flags
            return Result([b & ~reset for b in state] + slots)
    return Queue

"""DMA range ownership, retries and the completed packet queue."""
from peak import Peak, family_closure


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
            finish = (boundary | closing) & ~blocked & (accepted | nonempty)
            push = finish & ~kept[2]
            used = push.ite(kept + Count(1), kept)
            flags = [overflow | (finish & ~push), (nonempty | accepted) & ~finish,
                     (boundary | closing) & blocked, (damaged | (bad & accepted)) & ~finish]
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

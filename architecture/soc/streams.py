"""Per-site buffering and receive qualification."""
from peak import Peak, family_closure


@family_closure
def ingress(family):
    Bit = family.Bit
    Byte, Result = family.BitVector[8], family.BitVector[29]

    class Ingress(Peak):
        def __call__(self, run: Bit, transfer: Bit, learn: Bit, gated: Bit,
                     gate_open: Bit, space: Bit, data: Byte, mask: Byte, expected: Byte,
                     pending: Bit, learned: Bit, capture: Bit, buffered: Byte,
                     captured: Byte, reference: Byte) -> Result:
            equal = ((data ^ learned.ite(reference, expected)) & mask) == 0
            take = transfer & run
            save = take & learn
            store = take & gated & gate_open
            return Result([take & equal, take & ~equal, save,
                           store | (run & pending & ~space), run & (learned | capture)] +
                          list(store.ite(data, buffered)) + list(save.ite(data, captured)) +
                          list((run & capture).ite(captured, reference)))
    return Ingress


@family_closure
def endpoint(family):
    Bit = family.Bit
    Select, Byte, Result = [family.BitVector[n] for n in (3, 8, 12)]

    class Endpoint(Peak):
        def __call__(self, enabled: Bit, put: Bit, align: Bit, take: Bit,
                     data: Byte, full: Bit, tx_latch: Byte, alignment: Select) -> Result:
            occupied = enabled & (put | (full & ~take))
            payload = enabled.ite(put.ite(data, tx_latch), Byte(0))
            shift = align.ite(Select(0) - Select(data[:3]), alignment)
            return Result([occupied] + list(payload) + list(enabled.ite(shift, Select(0))))
    return Endpoint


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
def header(family):
    Bit = family.Bit
    Pos, Byte, Pattern, Result = [family.BitVector[n] for n in (3, 8, 24, 16)]

    class Header(Peak):
        def __call__(self, run: Bit, start: Bit, enabled: Bit, boundary: Bit,
                     transfer: Bit, delimiter: Bit, checking: Bit, wait_end: Bit,
                     pending: Bit, valid: Bit, buffered: Byte, data: Byte,
                     pattern: Pattern, position: Pos, different: Bit, header_ok: Bit,
                     check_ok: Bit, compare: Bit, verify: Bit, failed: Bit) -> Result:
            end = boundary & valid
            keep = run & ~start
            wanted = (position == 1).ite(Byte(pattern[:8]),
                     (position == 2).ite(Byte(pattern[8:16]), Byte(pattern[16:])))
            mismatch = different | (transfer & (position != 0) & (data != wanted))
            advance = transfer & (position != 5)
            index = (keep & ~end).ite(advance.ite(position + Pos(1), position), Pos(0))
            matched = end.ite(compare & (position == 4) & ~different, header_ok)
            checked = end.ite(verify & ~failed, check_ok)
            save = run & ~boundary & transfer
            delayed = enabled & ~start & (delimiter | pending) & (checking | wait_end)
            return Result(list(index) + [keep & ~end & mismatch, keep & matched,
                          keep & checked, run & ~boundary & (transfer | valid), delayed] +
                          list(save.ite(data, buffered)))
    return Header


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


@family_closure
def edge_return(family):
    """Select one row of an outer column using the one-based endpoint ABI."""
    Bit = family.Bit
    Site, Port = family.BitVector[4], family.BitVector[9]

    class EdgeReturn(Peak):
        def __call__(self, east: Bit, site: Site, top: Port, middle: Port,
                     bottom: Port) -> Port:
            zero = Port(0)
            a = east & (site == 4)
            b = site == east.ite(Site(8), Site(5))
            c = site == east.ite(Site(12), Site(9))
            return a.ite(top, zero) | b.ite(middle, zero) | c.ite(bottom, zero)
    return EdgeReturn

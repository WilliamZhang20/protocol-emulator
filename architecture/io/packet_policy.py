"""Programmable prefix, class, length and line checks for delimited packets."""
from peak import Peak, family_closure
from architecture.primitives.mux import select


@family_closure
def verdict(family):
    Bit = family.Bit
    Pair, Count, Time, Byte, Result, Rules = [
        family.BitVector[n] for n in (2, 4, 6, 8, 21, 64)]

    class Verdict(Peak):
        def __call__(self, run: Bit, check: Bit, framed: Bit, lock: Bit, pair: Pair,
                     rx_active: Bit, valid: Bit, ready: Bit, data: Byte, last: Bit,
                     bad: Bit, tx_last: Bit, low: Time, failed: Bit, count: Count,
                     kind: Pair, reject: Bit, echo: Bit, awaiting: Bit, rules: Rules) -> Result:
            prefix, reply = Byte(rules[:8]), Byte(rules[8:16])
            minimum, early_limit = Time(rules[16:22]), Time(rules[24:30])
            idle = pair == Pair(rules[22:24])
            forbidden = pair == Pair(rules[30:32])
            classes = list(rules[32:40])
            lo, hi = Count(rules[40:44]), Count(rules[44:48])
            fixed = Count(rules[48:52])
            checking, complement, measure, reject_pair = rules[52:56]
            mask = Byte(rules[56:64])

            holding = valid & last
            short = measure & low.bvult(minimum)
            wait = framed & holding & idle & short
            take = valid & ready & ~wait
            end = take & last
            width = (idle & short).ite(low + Time(1), low)
            duration = (run & (idle | holding)).ite(width, Time(0))
            illegal = check & reject_pair & rx_active & forbidden
            early = framed & measure & rx_active & ~low.bvult(early_limit)

            tag = Pair([select(classes[i::2], data[:2]) for i in range(2)])
            prefix_bad = checking & (count == 0) & (((data ^ prefix) & mask) != 0)
            check_bad = complement & (count == 1) & (Count(data[4:]) != ~Count(data[:4]))
            skip = framed & (count.bvult(Count(2)) | (kind != 1))
            outside = count.bvult(lo) | count.bvugt(hi)
            wrong = (kind == 2) | ((kind == 3) & (count != fixed)) | ((kind == 1) & outside)
            size_bad = ((count == 0) | ((count == 1) & (tag != 2)) |
                        (count.bvugt(Count(1)) & wrong))
            invalid = failed | illegal | early | bad | (framed & (prefix_bad | check_bad))
            fault = check & last & (invalid | (framed & (size_bad | short)))
            sticky = failed | illegal | early | (framed & holding & ~idle & short)
            fail = run & ~end & take.ite(invalid, sticky)
            next_reject = run & take.ite(last & framed & fault, reject | (framed & holding))
            size = (take & (count != 15)).ite(count + Count(1), count)
            next_count = (run & ~end).ite(size, Count(0))
            next_kind = (take & (count == 1)).ite(tag, kind)
            ack = (count == 1) & (data == reply) & ~fault
            own = end & ~awaiting & echo
            good = (kind == 1) & ~fault
            pending = run & ~own & (echo | (lock & tx_last))
            expect = run & ((awaiting & ~end) | (own & good))
            commit = run & end & awaiting & ack
            retry = run & ((end & awaiting & ~ack) | (own & ~good))
            return Result([fault, wait, skip] + list(duration) + [fail] + list(next_count) +
                          list(run.ite(next_kind, Pair(0))) + [next_reject, pending, expect, retry, commit])
    return Verdict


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

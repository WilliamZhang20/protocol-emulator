"""Packet checking, EOP qualification and retry ownership."""
from peak import Peak, family_closure


@family_closure
def verdict(family):
    Bit = family.Bit
    Pair, Count, Time, Byte, Result = [family.BitVector[n] for n in (2, 4, 6, 8, 21)]

    class Verdict(Peak):
        def __call__(self, run: Bit, check: Bit, usb: Bit, lock: Bit, pair: Pair,
                     rx_active: Bit, valid: Bit, ready: Bit, data: Byte, last: Bit,
                     bad: Bit, tx_last: Bit, low: Time, failed: Bit, count: Count,
                     pid: Pair, reject: Bit, echo: Bit, awaiting: Bit) -> Result:
            se0 = pair == 0
            holding = valid & last
            short = low.bvult(Time(48))
            wait = usb & holding & se0 & short
            take = valid & ready & ~wait
            end = take & last
            # Hold the measured SE0 width during writer backpressure.
            width = (se0 & short).ite(low + Time(1), low)
            duration = (run & (se0 | holding)).ite(width, Time(0))
            illegal = check & rx_active & (pair == 3)
            early = usb & rx_active & ~low.bvult(Time(16))
            sync_bad = (count == 0) & (data != 128)
            pid_bad = (count == 1) & (Count(data[4:]) != ~Count(data[:4]))
            subtype = Pair(data[:2])
            skip = usb & (count.bvult(Count(2)) | (pid != 1))
            outside = count.bvult(Count(3)) | count.bvugt(Count(11))
            wrong = (pid == 2) | ((pid == 3) & (count != 3)) | ((pid == 1) & outside)
            size_bad = ((count == 0) | ((count == 1) & (subtype != 2)) |
                        (count.bvugt(Count(1)) & wrong))
            invalid = failed | illegal | early | bad | (usb & (sync_bad | pid_bad))
            fault = check & last & (invalid | (usb & (size_bad | short)))
            sticky = failed | illegal | early | (usb & holding & ~se0 & short)
            fail = run & ~end & take.ite(invalid, sticky)
            next_reject = run & take.ite(last & usb & fault, reject | (usb & holding))
            size = (take & (count != 15)).ite(count + Count(1), count)
            next_count = (run & ~end).ite(size, Count(0))
            code = Pair([subtype[0], subtype[1] ^ subtype[0]])
            kind = (take & (count == 1)).ite(code, pid)
            ack = (count == 1) & (data == 210) & ~fault
            own = end & ~awaiting & echo
            good = (pid == 1) & ~fault
            pending = run & ~own & (echo | (lock & tx_last))
            expect = run & ((awaiting & ~end) | (own & good))
            commit = run & end & awaiting & ack
            retry = run & ((end & awaiting & ~ack) | (own & ~good))
            return Result([fault, wait, skip] + list(duration) + [fail] + list(next_count) +
                          list(run.ite(kind, Pair(0))) + [next_reject, pending, expect, retry, commit])
    return Verdict

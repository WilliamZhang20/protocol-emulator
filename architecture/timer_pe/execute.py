"""Timing operations shared with the serial site's local counter."""
from architecture.sequencer.isa import CLOCK, DELAY, SHIFT, STREAK, TIMEOUT, WAIT
from architecture.timer_pe.datapath import timer_step


class Timer:
    def __init__(self, family):
        self.family = family
        self.timer = timer_step(family)()

    def step(self, q, phase, write, tick, counter, tap_counter, serial_site, sample,
             param_we, param_data, din, constants):
        Bit = self.family.Bit
        Op, Tag = self.family.BitVector[3], self.family.BitVector[4]
        op, arg, tag = phase.op, phase.arg, phase.tag
        launch, step, dest, same = phase.launch, phase.step, phase.dest, phase.same
        active, clock = q.active, op == CLOCK
        zero, one = Bit(0), Bit(1)
        # Dedicated timers accept phase correction. Serial sites can count locally.
        timed = (op != WAIT) & op.bvult(Op(SHIFT))
        count_from = (active & ~q.entering).ite(q.work, arg)
        resync = ~serial_site & clock & sample
        dec = self.timer(count_from, constants[32:], constants[16:32], resync)
        near_limit = tap_counter & (q.level | (active & (q.work == 1)))

        count = tick & timed & counter
        override = param_we & (phase.operand == 3)
        write(count & override, active=one, level=param_data == 0)
        counting = count & ~override & (active | launch)
        restart = step & (op == STREAK) & (din == constants[31])
        write(counting, active=one)
        write(counting & (~active | restart), level=arg == 0)
        decrement = counting & ~restart & step & (count_from != 0)
        write(decrement & (count_from == 1), level=same, active=same, pulse=tag, pc=dest)

        # A transition between clocks preloads the destination interval.
        timer = tick & timed & ~counter
        timeout = (op == TIMEOUT) & phase.pred & (active | launch)
        write(timer & timeout, pc=dest, active=zero, pulse=tag)
        waiting = ~active & ~(q.entering & clock)
        advance_timer = step & ~(clock & din)
        preload = waiting.ite(launch, ~advance_timer & q.entering & clock)
        write(timer & ~timeout & preload, active=one)
        fire = timer & ~timeout & ~waiting & advance_timer
        write(fire, active=one)
        expire = fire & (count_from == 1)
        write(expire, pc=dest, active=zero, pulse=tag)
        write(expire & clock, level=~q.level, entering=~same & ~resync)
        repeat = expire & same & (clock | ((op == DELAY) & launch))
        write(repeat, active=one)
        write(repeat & (op == DELAY) & (phase.source != 1), pulse=Tag(0))
        write(fire & resync, active=one)

        # Select a single 16-bit source after resolving timer control priority.
        use_dec = decrement | (fire & (~repeat | resync))
        reload = (counting & (~active | restart)) | (timer & ~timeout & preload) | repeat
        write(count & override, work=param_data)
        write(reload, work=arg)
        write(use_dec, work=dec)
        return near_limit

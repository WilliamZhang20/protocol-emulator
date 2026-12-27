"""One local PE clock. Later writes override earlier writes on the same edge."""
from peak import Peak, family_closure


@family_closure
def execute(family):
    Bit = family.Bit
    PC, Op, Tag, Length, Byte, Word, Constants, Result = [
        family.BitVector[n] for n in (2, 3, 4, 5, 8, 16, 48, 112)]

    class Execute(Peak):
        def __call__(self, rst_n: Bit, run: Bit, clear: Bit, din: Bit,
                     param_we: Bit, param_data: Word, constants: Constants,
                     op: Op, operand: PC, dest: PC, tag: Tag, source: Op,
                     launch: Bit, step: Bit, pred: Bit, arg: Word,
                     frame: Bit, timed: Bit, counter: Bit, resync: Bit,
                     count_from: Word, dec: Word, tx_valid: Bit, tx_data: Word,
                     rx_ready: Bit, room: Bit, admit: Bit, issue: Bit, beat: Bit,
                     advance: Bit, last: Bit, end_word: Bit, delayed: Bit,
                     sampled: Word, manchester: Bit, nrzi: Bit, immediate: Bit,
                     launch_data: Word, next_line: Bit, next_ones: Op, code_fault: Bit,
                     pc: PC, work: Word, active: Bit, level: Bit, rx_data: Word,
                     rx_valid: Bit, fault: Bit, receive: Word, bits_left: Length,
                     divider: Byte, fmt: Word, lead: Bit, line: Bit, ones: Op,
                     entering: Bit, late_end: Bit, live: Word) -> Result:
            zero, one = Bit(0), Bit(1)
            enabled = rst_n & run
            tick = enabled & ~clear
            same = dest == pc
            clock = op == 4
            pace = Byte(fmt[8:])
            state = dict(pc=pc, work=work, active=active, level=level, pulse=Tag(0),
                         rx_data=rx_data, rx_valid=rx_valid, fault=fault, receive=receive,
                         bits_left=bits_left, divider=divider, fmt=fmt, lead=lead,
                         started=zero, line=line, ones=ones, entering=zero,
                         late_bit=tick & frame & active & delayed & advance & ~last,
                         late_end=tick & delayed & last & room,
                         live=rst_n.ite(param_we.ite(param_data, live), Word(constants[:16])))

            def write(condition, **fields):
                for key, value in fields.items():
                    state[key] = condition.ite(value, state[key])

            write(~enabled, pc=PC(0), work=Word(0), active=zero,
                  level=rst_n & counter & (arg == 0), rx_valid=zero, fault=zero,
                  line=zero, ones=Op(0), receive=Word(0), rx_data=Word(0),
                  bits_left=Length(0), divider=Byte(0), fmt=Word(0), lead=zero)
            write(enabled & rx_ready, rx_valid=zero)
            write(enabled & late_end, rx_data=Word([din]+list(rx_data[:15])), rx_valid=one)
            write(enabled & clear, pulse=(nrzi & active).ite(Tag(2), Tag(0)),
                  line=zero, ones=Op(0), active=zero, level=counter & (arg == 0),
                  work=Word(0), pc=PC(0))
            write(tick & (op == 0) & launch, pc=dest, pulse=tag)

            # Completing a frame and admitting the next one can share an edge.
            moving = tick & frame & active
            write(moving, receive=sampled)
            write(moving & beat, lead=zero)
            write(moving & beat & manchester, line=~line)
            write(moving & beat & nrzi, line=next_line, ones=next_ones)
            write(moving & beat & nrzi & code_fault, fault=one)
            write(moving & (pace != 0), divider=beat.ite(pace, divider - Byte(1)))
            write(moving & advance, work=work << Word(1), bits_left=bits_left - Length(1))
            done = moving & last
            stop = end_word | (manchester & ~tx_valid)
            write(done, active=zero, pc=dest, pulse=stop.ite(tag | Tag(2), tag))
            write(done & room, rx_data=sampled, rx_valid=~delayed)
            write(done & ~room, fault=one)
            load = tick & frame & (~active | (last & same)) & issue & admit
            variable = (op == 7) & constants[40]
            width = variable.ite(Length(list(tx_data[:4])+[zero]), Length(arg[:5]))
            write(load, active=one, receive=Word(0), fmt=arg, bits_left=width,
                  lead=arg[6], started=~active, work=launch_data,
                  divider=arg[5].ite(Byte(constants[32:40]), Byte(arg[8:])))
            write(load & ~active, line=zero, ones=Op(0))
            write(load & nrzi & ((op == 7) | immediate),
                  line=(active & line) ^ ~launch_data[15],
                  ones=launch_data[15].ite(active.ite(ones + Op(1), Op(1)), Op(0)))

            count = tick & timed & counter
            override = param_we & (operand == 3)
            write(count & override, active=one, work=param_data, level=param_data == 0)
            counting = count & ~override & (active | launch)
            restart = step & (op == 3) & (din == constants[31])
            write(counting, active=one)
            write(counting & (~active | restart), work=arg, level=arg == 0)
            decrement = counting & ~restart & step & (count_from != 0)
            write(decrement, work=dec)
            write(decrement & (count_from == 1), level=same, active=same, pulse=tag, pc=dest)

            # A transition between clocks preloads the destination interval.
            timer = tick & timed & ~counter
            timeout = (op == 5) & pred & (active | launch)
            write(timer & timeout, pc=dest, active=zero, pulse=tag)
            waiting = ~active & ~(entering & clock)
            advance_timer = step & ~(clock & din)
            preload = waiting.ite(launch, ~advance_timer & entering & clock)
            write(timer & ~timeout & preload, active=one, work=arg)
            fire = timer & ~timeout & ~waiting & advance_timer
            write(fire, active=one, work=dec)
            expire = fire & (count_from == 1)
            write(expire, pc=dest, active=zero, pulse=tag)
            write(expire & clock, level=~level, entering=~same & ~resync)
            repeat = expire & same & (clock | ((op == 1) & launch))
            write(repeat, active=one, work=arg)
            write(repeat & (op == 1) & (source != 1), pulse=Tag(0))
            write(fire & resync, work=dec, active=one)
            bits = []
            for value in state.values():
                bits.extend([value] if isinstance(value, Bit) else list(value))
            return Result(bits)
    return Execute

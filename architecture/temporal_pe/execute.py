"""A call returns pre-edge pins and commits one timer or serial PE clock."""
from collections import namedtuple

from peak import Peak, family_closure, name_outputs

from architecture.temporal_pe.datapath import frame_admission, line_step, timer_step
from architecture.temporal_pe.decode import phase_control
from architecture.temporal_pe.isa import (CLOCK, COUNT, DELAY, DEPTH, SHIFT, START, STREAK,
                                 TIMEOUT, WAIT, WIDTH as ROW_BITS, XFER, FrameFormat,
                                 SerialMode)
from architecture.temporal_pe.paging import fetch_guard
from architecture.temporal_pe.registers import WIDTH, Updates, unpack


Phase = namedtuple("Phase", "launch step pred dest tag operand op source arg same")
Frame = namedtuple("Frame", "tx_ready pin launch_data beat issue room advance last")
Outputs = namedtuple("Outputs", "tx_ready serial near_limit rx_data rx_valid fault pulse level active pc trace")


def select_row(kind, index, words):
    """One shared row decode for all bits of the selected word."""
    result = kind(0)
    for i, word in enumerate(words):
        result |= (index == i).ite(kind(word), kind(0))
    return result


@family_closure
def temporal_pe(family):
    Bit = family.Bit
    PC, Op, Tag, Length, Events, Byte, Word, Instruction, Constants, Program = [
        family.BitVector[n] for n in (2, 3, 4, 5, 6, 8, 16, 20, 48, 80)]
    State = family.BitVector[WIDTH]
    Trace = family.BitVector[69]

    class TemporalPE(Peak):
        def __init__(self, state=None):
            self.state = family.gen_attr_register(State, 0)() if state is None else state
            self.fetch = fetch_guard(family)()
            self.decode = phase_control(family)()
            self.coding = line_step(family)()
            self.admit = frame_admission(family)()
            self.timer = timer_step(family)()

        @property
        def registers(self):
            return unpack(self.state)

        def _fetch(self, q, parked, code, constants, events):
            rows = [code[i*ROW_BITS:(i+1)*ROW_BITS] for i in range(DEPTH)]
            raw = select_row(Instruction, q.pc, rows)
            ins = self.fetch(parked, raw)
            control = self.decode(ins, events)
            launch, step, pred = control[0], control[1], control[2]
            dest, tag, operand, op = control[3:5], control[5:9], control[9:11], control[11:14]
            source = ins[START]
            arg = select_row(Word, operand, [constants[:16], constants[16:32], constants[32:], q.live])
            return ins, Phase(launch, step, pred, dest, tag, operand, op, source, arg, dest == q.pc)

        @name_outputs(tx_ready=Bit, serial=Bit, near_limit=Bit, rx_data=Word, rx_valid=Bit,
                      fault=Bit, pulse=Tag, level=Bit, active=Bit, pc=PC, trace=Trace)
        def __call__(self, serial_site: Bit, rst_n: Bit, run: Bit, parked: Bit,
                     code: Program, constants: Constants, events: Events,
                     clear: Bit, din: Bit, sample: Bit, param_we: Bit, param_data: Word,
                     tx_valid: Bit, tx_data: Word, rx_ready: Bit):
            q = self.registers
            ins, phase = self._fetch(q, parked, code, constants, events)
            op, arg = phase.op, phase.arg
            active = q.active
            enabled = rst_n & run
            tick = enabled & ~clear
            counter = (op == COUNT) | (op == STREAK)
            frame = serial_site & ((op == SHIFT) | (op == XFER))
            nrzi = frame & constants[SerialMode.NRZI]
            zero, one = Bit(0), Bit(1)
            updates = Updates(q, pulse=Tag(0), started=zero, entering=zero,
                              live=rst_n.ite(param_we.ite(param_data, q.live), Word(constants[:16])))
            write = updates.write
            write(~enabled, pc=PC(0), work=Word(0), active=zero,
                  level=rst_n & counter & (arg == 0), rx_valid=zero, fault=zero,
                  line=zero, ones=Op(0), receive=Word(0), rx_data=Word(0),
                  bits_left=Length(0), divider=Byte(0), fmt=Word(0), lead=zero)
            write(enabled & rx_ready, rx_valid=zero)
            write(enabled & q.late_end, rx_data=Word([din] + list(q.rx_data[:15])), rx_valid=one)
            write(enabled & clear, pulse=(nrzi & active).ite(Tag(2), Tag(0)),
                  line=zero, ones=Op(0), active=zero, level=counter & (arg == 0),
                  work=Word(0), pc=PC(0))
            write(tick & (op == WAIT) & phase.launch, pc=phase.dest, pulse=phase.tag)

            link = self._serial(q, phase, updates, tick, frame, nrzi, constants, din,
                                sample, tx_valid, tx_data, rx_ready)
            near_limit = self._time(q, phase, write, tick, counter, serial_site, sample,
                                    param_we, param_data, din, constants)
            self.state = State(updates.bits())
            trace = Trace(list(ins) + list(op) + list(phase.dest) + list(phase.tag)
                          + list(arg) + list(link.launch_data)
                          + [phase.launch, phase.step, phase.pred, link.beat, link.issue,
                             link.room, link.advance, link.last])
            return Outputs(link.tx_ready, link.pin, near_limit, q.rx_data, q.rx_valid, q.fault,
                           q.pulse, q.level, q.active, q.pc, trace)

        def _serial(self, q, phase, updates, tick, frame, nrzi, constants, din,
                    sample, tx_valid, tx_data, rx_ready):
            op, arg, tag = phase.op, phase.arg, phase.tag
            launch, step, dest, same = phase.launch, phase.step, phase.dest, phase.same
            active, line, work = q.active, q.line, q.work
            zero, one = Bit(0), Bit(1)
            # Coding and sampling use the old shift word, even on a simultaneous reload.
            pace = q.fmt[FrameFormat.PERIOD]
            beat = (pace != 0).ite(q.divider == 1, step)
            offset = q.fmt[FrameFormat.OFFSET] & (pace == 0)
            manchester = frame & constants[SerialMode.MANCHESTER]
            immediate = nrzi & constants[SerialMode.IMMEDIATE]
            launch_data = immediate.ite(constants[16:32], tx_data)
            coding = self.coding(q.ones, line, din, work[14], (op == SHIFT) & ~immediate,
                                 nrzi & constants[SerialMode.STUFF])
            stuffed, code_fault, next_line, next_ones = coding[0], coding[1], coding[2], coding[3:]
            advance = beat & ~stuffed & (~manchester | line) & ~q.lead & ~(offset & q.started)
            delayed = (op == XFER) & constants[SerialMode.DELAY_SAMPLE]
            capture = (op == XFER).ite(delayed.ite(q.late_bit, sample), advance)
            data = nrzi.ite(line == din, din)
            sampled = capture.ite(Word([data] + list(q.receive[:15])), q.receive)
            end_word = constants[SerialMode.END_WORD] & (op == XFER).ite(~work[14], sample)
            terminal = q.fmt[FrameFormat.END_ON_SAMPLE].ite(sample & ~q.lead, advance)
            last = frame & active & terminal & (q.bits_left == 1)
            issue = (launch | (last & (offset | constants[SerialMode.CONTINUOUS]))) & ~(last & end_word)
            room = ~q.rx_valid | rx_ready
            admit = self.admit(op == SHIFT, tx_valid, room)
            tx_ready = tick & frame & (op == XFER) & issue & (~active | (last & same)) & room
            raw_serial = (frame & active).ite(work[15], Bit(1))
            serial = (offset & ~q.started).ite(q.serial_q, raw_serial)
            serial = manchester.ite(active & (work[15] ^ ~line), serial)
            serial = nrzi.ite(active & line, serial)

            updates.assign(serial_q=raw_serial,
                           late_bit=tick & frame & active & delayed & advance & ~last,
                           late_end=tick & delayed & last & room)
            write = updates.write
            # Completing a frame and admitting the next one can share an edge.
            moving = tick & frame & active
            write(moving, receive=sampled)
            write(moving & beat, lead=zero)
            write(moving & beat & manchester, line=~line)
            write(moving & beat & nrzi, line=next_line, ones=next_ones)
            write(moving & beat & nrzi & code_fault, fault=one)
            write(moving & (pace != 0), divider=beat.ite(pace, q.divider - Byte(1)))
            write(moving & advance, work=work << Word(1), bits_left=q.bits_left - Length(1))
            done = moving & last
            stop = end_word | (manchester & ~tx_valid)
            write(done, active=zero, pc=dest, pulse=stop.ite(tag | Tag(2), tag))
            write(done & room, rx_data=sampled, rx_valid=~delayed)
            write(done & ~room, fault=one)
            load = tick & frame & (~active | (last & same)) & issue & admit
            variable = (op == XFER) & constants[SerialMode.VARIABLE_WIDTH]
            width = variable.ite(Length(list(tx_data[:4]) + [zero]), Length(arg[FrameFormat.LENGTH]))
            write(load, active=one, receive=Word(0), fmt=arg, bits_left=width,
                  lead=arg[FrameFormat.LEAD], started=~active, work=launch_data,
                  divider=arg[FrameFormat.OFFSET].ite(Byte(constants[32:40]), Byte(arg[FrameFormat.PERIOD])))
            write(load & ~active, line=zero, ones=Op(0))
            write(load & nrzi & ((op == XFER) | immediate),
                  line=(active & line) ^ ~launch_data[15],
                  ones=launch_data[15].ite(active.ite(q.ones + Op(1), Op(1)), Op(0)))

            return Frame(tx_ready, serial, launch_data, beat, issue, room, advance, last)

        def _time(self, q, phase, write, tick, counter, serial_site, sample,
                  param_we, param_data, din, constants):
            op, arg, tag = phase.op, phase.arg, phase.tag
            launch, step, dest, same = phase.launch, phase.step, phase.dest, phase.same
            active, clock = q.active, op == CLOCK
            zero, one = Bit(0), Bit(1)
            # Dedicated timers accept phase correction. Serial sites can count locally.
            timed = (op != WAIT) & op.bvult(Op(SHIFT))
            count_from = (active & ~q.entering).ite(q.work, arg)
            resync = ~serial_site & clock & sample
            dec = self.timer(count_from, constants[32:], constants[16:32], resync)
            near_limit = timed & counter & (q.level | (active & (q.work == 1)))

            count = tick & timed & counter
            override = param_we & (phase.operand == 3)
            write(count & override, active=one, work=param_data, level=param_data == 0)
            counting = count & ~override & (active | launch)
            restart = step & (op == STREAK) & (din == constants[31])
            write(counting, active=one)
            write(counting & (~active | restart), work=arg, level=arg == 0)
            decrement = counting & ~restart & step & (count_from != 0)
            write(decrement, work=dec)
            write(decrement & (count_from == 1), level=same, active=same, pulse=tag, pc=dest)

            # A transition between clocks preloads the destination interval.
            timer = tick & timed & ~counter
            timeout = (op == TIMEOUT) & phase.pred & (active | launch)
            write(timer & timeout, pc=dest, active=zero, pulse=tag)
            waiting = ~active & ~(q.entering & clock)
            advance_timer = step & ~(clock & din)
            preload = waiting.ite(launch, ~advance_timer & q.entering & clock)
            write(timer & ~timeout & preload, active=one, work=arg)
            fire = timer & ~timeout & ~waiting & advance_timer
            write(fire, active=one, work=dec)
            expire = fire & (count_from == 1)
            write(expire, pc=dest, active=zero, pulse=tag)
            write(expire & clock, level=~q.level, entering=~same & ~resync)
            repeat = expire & same & (clock | ((op == DELAY) & launch))
            write(repeat, active=one, work=arg)
            write(repeat & (op == DELAY) & (phase.source != 1), pulse=Tag(0))
            write(fire & resync, work=dec, active=one)
            return near_limit

    return TemporalPE


@family_closure
def transition(family):
    """Expose the register boundary to Magma and the one-step SMT proof."""
    Bit = family.Bit
    Events, Word, Constants, Program, State, Result = [
        family.BitVector[n] for n in (6, 16, 48, 80, WIDTH, WIDTH+72)]
    PE = temporal_pe(family)

    class Transition(Peak):
        def __call__(self, serial_site: Bit, rst_n: Bit, run: Bit, parked: Bit,
                     code: Program, constants: Constants, events: Events,
                     clear: Bit, din: Bit, sample: Bit, param_we: Bit, param_data: Word,
                     tx_valid: Bit, tx_data: Word, rx_ready: Bit, current: State) -> Result:
            pe = PE(current)
            signals = pe(serial_site, rst_n, run, parked, code, constants, events, clear,
                         din, sample, param_we, param_data, tx_valid, tx_data, rx_ready)
            pins = family.BitVector[3]([signals.tx_ready, signals.serial, signals.near_limit])
            return pe.state.concat(pins).concat(signals.trace)
    return Transition

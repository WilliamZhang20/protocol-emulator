"""A call returns pre-edge pins and commits one timer or serial PE clock."""
from collections import namedtuple

from peak import Peak, family_closure, name_outputs

from architecture.primitives.transition import adapter
from architecture.serial_pe.execute import Serializer
from architecture.serial_pe.format import SerialMode
from architecture.timer_pe.execute import Timer
from architecture.sequencer.decode import phase_control
from architecture.sequencer.isa import COUNT, DEPTH, SHIFT, START, STREAK, WAIT, WIDTH as ROW_BITS, XFER
from architecture.sequencer.paging import fetch_guard
from architecture.sequencer.registers import STATE, WIDTH, Updates


Phase = namedtuple("Phase", "launch step pred dest tag operand op source arg same")


def boundary_ports(family):
    bit = family.Bit
    return dict(tx_ready=bit, serial=bit, near_limit=bit, frame_events=family.BitVector[4],
                final_high=bit, **observations(family))


def observations(family):
    bit, bv = family.Bit, family.BitVector
    return dict(ins=bv[ROW_BITS], op=bv[3], dest=bv[2], tag=bv[4], arg=bv[16], launch_data=bv[16],
                launch=bit, step=bit, pred=bit, beat=bit, issue=bit, room=bit, advance=bit, last=bit)


def select_row(kind, index, words):
    """One shared row decode for all bits of the selected word."""
    result = kind(0)
    for i, word in enumerate(words):
        result |= (index == i).ite(kind(word), kind(0))
    return result


@family_closure
def sequencer(family):
    Bit = family.Bit
    PC, Op, Tag, Length, Events, Byte, Word, Instruction, Constants, Program = [
        family.BitVector[n] for n in (2, 3, 4, 5, 6, 8, 16, 20, 48, 80)]
    State = family.BitVector[WIDTH]
    ports = dict(rx_data=Word, rx_valid=Bit, fault=Bit, pulse=Tag, level=Bit,
                 active=Bit, pc=PC, **boundary_ports(family))
    Outputs = namedtuple("Outputs", ports)

    class Sequencer(Peak):
        def __init__(self, state=None, classes=None):
            self.classes = classes
            self.state = family.gen_attr_register(State, 0)() if state is None else state
            self.fetch = fetch_guard(family)()
            self.decode = phase_control(family)()
            self.serializer = Serializer(family)
            self.timer = Timer(family)

        @property
        def registers(self):
            return STATE.unpack(self.state)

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

        @name_outputs(**ports)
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
            # The standalone model has a complete instruction. The tile samples
            # both predicates for every row at the page publication edge.
            tap_counter, tap_frame = counter, frame
            if self.classes is not None:
                rows = [self.classes[2*i:2*i+2] for i in range(DEPTH)]
                selected = select_row(PC, q.pc, rows)
                tap_counter, tap_frame = selected[0], serial_site & selected[1]
            nrzi = frame & constants[SerialMode.NRZI]
            zero, one = Bit(0), Bit(1)
            updates = Updates(q, pulse=Tag(0), started=zero, entering=zero,
                              live=rst_n.ite(param_we.ite(param_data, q.live), Word(constants[:16])))
            write = updates.write
            write(~enabled, pc=PC(0), work=Word(0), active=zero,
                  level=rst_n & counter & (arg == 0), rx_valid=zero, fault=zero,
                  line=zero, ones=Op(0), receive=Word(0), rx_data=Word(0),
                  divider=Byte(0), fmt=Word(0), lead=zero)
            write(enabled & rx_ready, rx_valid=zero)
            # A delayed sample uses the current row's data binding after a branch.
            pending = enabled & q.late_end
            room = ~q.rx_valid | rx_ready
            write(pending & room, rx_data=Word([din] + list(q.receive[:15])), rx_valid=one)
            write(pending & ~room, fault=one)
            write(enabled & clear, pulse=(nrzi & active).ite(Tag(2), Tag(0)),
                  line=zero, ones=Op(0), active=zero, level=counter & (arg == 0),
                  work=Word(0), pc=PC(0))
            write(tick & (op == WAIT) & phase.launch, pc=phase.dest, pulse=phase.tag)

            link = self.serializer.step(q, phase, updates, tick, frame, tap_frame, nrzi, constants, din,
                                        sample, tx_valid, tx_data, rx_ready)
            near_limit = self.timer.step(q, phase, write, tick, counter, tap_counter, serial_site, sample,
                                         param_we, param_data, din, constants)
            # Reset wins even if the stored count and all frame inputs are unknown.
            write(~enabled, bits_left=Length(0))
            self.state = State(updates.bits())
            return Outputs(
                rx_data=q.rx_data, rx_valid=q.rx_valid, fault=q.fault, pulse=q.pulse,
                level=q.level, active=q.active, pc=q.pc, tx_ready=link.tx_ready, serial=link.pin,
                near_limit=near_limit, frame_events=Tag([link.load, link.defer, link.publish, pending & room]),
                final_high=tap_frame & (q.bits_left == 1) & link.pin,
                ins=ins, op=op, dest=phase.dest, tag=phase.tag, arg=arg, launch_data=link.launch_data,
                launch=phase.launch, step=phase.step, pred=phase.pred, beat=link.beat,
                issue=link.issue, room=link.room, advance=link.advance, last=link.last)

    return Sequencer


@family_closure
def transition(family):
    registers = {"current": family.BitVector[WIDTH], "classes": family.BitVector[2 * DEPTH]}

    ports = boundary_ports(family)
    Result = namedtuple("Result", ["next_state", *ports])

    @adapter(sequencer(family), registers)
    @name_outputs(next_state=registers["current"], **ports)
    def Transition(pe, signals):
        return Result(pe.state, *(getattr(signals, name) for name in ports))
    return Transition

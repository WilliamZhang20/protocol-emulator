"""Serial frame admission, sampling and simultaneous completion/reload."""
from collections import namedtuple

from architecture.sequencer.isa import SHIFT, XFER
from architecture.serial_pe.datapath import frame_admission, line_step
from architecture.serial_pe.format import FrameFormat, SerialMode

Frame = namedtuple("Frame", "tx_ready pin launch_data beat issue room advance last load defer publish capture_word")


class Serializer:
    def __init__(self, family):
        self.family = family
        self.coding = line_step(family)()
        self.admit = frame_admission(family)()

    def step(self, q, phase, updates, tick, frame, tap_frame, nrzi, constants, din,
             sample, tx_valid, tx_data, rx_ready, frame_rx):
        Bit = self.family.Bit
        Op, Tag, Length, Byte, Word = [self.family.BitVector[n] for n in (3, 4, 5, 8, 16)]
        op, arg, tag = phase.op, phase.arg, phase.tag
        launch, step, dest, same = phase.launch, phase.step, phase.dest, phase.same
        active, line, work = q.active, q.line, q.work
        zero, one = Bit(0), Bit(1)
        # Coding and sampling use the old shift word, even on a simultaneous reload.
        pace = q.fmt[FrameFormat.PERIOD]
        end_on_sample = q.fmt[FrameFormat.END_ON_SAMPLE]
        at_end = end_on_sample & ~q.lead & (q.bits_left == 1)
        # Hold the last symbol until the independent sample strobe arrives.
        beat = (pace != 0).ite(q.divider == 1, step) & ~(at_end & ~sample)
        offset = q.fmt[FrameFormat.OFFSET] & (pace == 0)
        manchester = frame & constants[SerialMode.MANCHESTER]
        immediate = nrzi & constants[SerialMode.IMMEDIATE]
        launch_data = immediate.ite(constants[16:32], tx_data)
        coding = self.coding(q.ones, line, din, work[14], (op == SHIFT) & ~immediate,
                             nrzi & constants[SerialMode.STUFF])
        stuffed, code_fault, next_line, next_ones = coding[0], coding[1], coding[2], coding[3:]
        advance = beat & ~stuffed & (~manchester | line) & ~q.lead & ~(offset & q.started)
        delayed = (op == XFER) & constants[SerialMode.DELAY_SAMPLE]
        capture = (op == XFER).ite(delayed.ite(q.late_bit, sample), advance | (at_end & sample))
        data = nrzi.ite(line == din, din)
        shifted = Word([data] + list(q.receive[:15]))
        sampled = capture.ite(shifted, q.receive)
        end_word = constants[SerialMode.END_WORD] & (op == XFER).ite(~work[14], sample)
        terminal = end_on_sample.ite(sample & ~q.lead, advance)
        last = frame & active & terminal & (q.bits_left == 1)
        request = (launch | (last & (offset | constants[SerialMode.CONTINUOUS]))) & ~(last & end_word)
        variable = (op == XFER) & constants[SerialMode.VARIABLE_WIDTH]
        width = variable.ite(Length(list(tx_data[:4]) + [zero]), Length(arg[FrameFormat.LENGTH]))
        bad_width = (width == 0) | width.bvugt(Length(16))
        invalid = (nrzi & manchester) | (bad_width & (~variable | tx_valid))
        room = ~q.rx_valid | rx_ready
        # Reserve the receive slot before launch. A completing or delayed
        # frame still owns it until publication and downstream acceptance.
        vacant = room & ~active & ~q.late_end
        request = request & (~frame_rx | vacant)
        issue = request & ~invalid
        admit = self.admit(op == SHIFT, tx_valid, room)
        can_load = tick & frame & (~active | (last & same))
        tx_ready = can_load & (op == XFER) & issue & room
        raw_serial = (frame & active).ite(work[15], Bit(1))
        pin = (tap_frame & active).ite(work[15], one)
        serial = (offset & ~q.started).ite(q.serial_q, pin)
        serial = (tap_frame & constants[SerialMode.MANCHESTER]).ite(active & (work[15] ^ ~line), serial)
        serial = (tap_frame & constants[SerialMode.NRZI]).ite(active & line, serial)

        updates.assign(serial_q=raw_serial,
                       late_bit=tick & frame & active & delayed & advance & ~last,
                       late_end=tick & delayed & last & room)
        write = updates.write
        # Completing a frame and admitting the next one can share an edge.
        moving = tick & frame & active
        write(moving & capture, receive=shifted)
        write(moving & beat, lead=zero)
        write(moving & beat & manchester, line=~line)
        write(moving & beat & nrzi, line=next_line, ones=next_ones)
        write(moving & beat & nrzi & code_fault, fault=one)
        write(moving & (pace != 0), divider=beat.ite(pace, q.divider - Byte(1)))
        write(moving & advance, work=work << Word(1), bits_left=q.bits_left - Length(1))
        done = moving & last
        stop = end_word | (manchester & ~tx_valid)
        write(done, active=zero, pc=dest, pulse=stop.ite(tag | Tag(2), tag))
        write(done & ~room, fault=one)
        write(can_load & request & invalid & admit, fault=one)
        load = can_load & issue & admit
        # Leave the partial word in receive until the delayed final sample.
        # On that edge a reloaded XFER has no earlier beat to capture.
        write(q.late_end | (load & ~(done & delayed)), receive=Word(0))
        write(load, active=one, fmt=arg, bits_left=width,
              lead=arg[FrameFormat.LEAD], started=~active, work=launch_data,
              divider=arg[FrameFormat.OFFSET].ite(Byte(constants[32:40]), Byte(arg[FrameFormat.PERIOD])))
        write(load & ~active, line=zero, ones=Op(0))
        write(load & nrzi & ((op == XFER) | immediate),
              line=(active & line) ^ ~launch_data[15],
              ones=launch_data[15].ite(active.ite(q.ones + Op(1), Op(1)), Op(0)))

        return Frame(tx_ready, serial, launch_data, beat, issue, room, advance, last,
                     load, done & room & delayed, done & room & ~delayed, sampled)

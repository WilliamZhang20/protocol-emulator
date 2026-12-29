"""Serial frame admission, sampling and simultaneous completion/reload."""
from collections import namedtuple

from architecture.sequencer.isa import SHIFT, XFER
from architecture.serial_pe.datapath import frame_admission, line_step
from architecture.serial_pe.format import FrameFormat, SerialMode

Frame = namedtuple("Frame", "tx_ready pin launch_data beat issue room advance last")


class Serializer:
    def __init__(self, family):
        self.family = family
        self.coding = line_step(family)()
        self.admit = frame_admission(family)()

    def step(self, q, phase, updates, tick, frame, tap_frame, nrzi, constants, din,
             sample, tx_valid, tx_data, rx_ready):
        Bit = self.family.Bit
        Op, Tag, Length, Byte, Word = [self.family.BitVector[n] for n in (3, 4, 5, 8, 16)]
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

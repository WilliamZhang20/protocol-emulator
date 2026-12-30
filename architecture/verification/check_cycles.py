"""Exercise persistent PEak instances across clock edges without the RTL adapters."""
from peak import family

from architecture.logic_pe.tile import paired_tile
from architecture.memory.descriptors import reader_events
from architecture.mesh.feedback import feedback
from architecture.sequencer.execute import sequencer
from architecture.sequencer.registers import WIDTH
from architecture.sequencer.isa import SHIFT, XFER
from architecture.serial_pe.format import FrameFormat, SerialMode
from architecture.serial_pe.framing import endpoint, payload


def edge(pe, **inputs):
    ports = type(pe).input_t.field_dict
    assert inputs.keys() <= ports.keys()
    return pe(*(kind(inputs.get(name, 0)) for name, kind in ports.items()))


def value(signal):
    # All stimuli are concrete, including in the symbolic family.
    expr = getattr(signal, "value", None)
    return int(expr.constant_value()) if hasattr(expr, "constant_value") else int(signal)


def logic(f):
    tile = paired_tile(f)()
    pins = dict(cfg=0xffff, run=1, rst_n=1)
    assert value(edge(tile, **pins, hw=1, hmask=5, hdata=7)) == 0
    assert value(tile.q) == 1 and value(tile.h) == 5
    assert value(edge(tile, **pins)) == 1 and value(tile.h) == 5
    assert value(edge(tile)) == 1
    assert value(tile.q) == value(tile.h) == 0


def temporal(f):
    for reset, run in ((0, 1), (1, 0)):
        dirty = sequencer(f)(f.BitVector[WIDTH]((1 << WIDTH) - 1))
        edge(dirty, serial_site=1, rst_n=reset, run=run, parked=1, tx_valid=1)
        assert value(dirty.registers.bits_left) == value(dirty.registers.active) == 0

    timer, serial = sequencer(f)(), sequencer(f)()
    # Start and step are always true. Both operations branch to row 1.
    start_step = (1 << 14) | (1 << 11) | (1 << 4)
    delay = dict(rst_n=1, run=1, code=(1 << 17) | start_step, constants=2)
    edge(timer, **delay, parked=1)
    assert value(timer.registers.active) == 0
    for expected in (2, 1, 0):
        assert value(edge(timer, **delay).pc) == 0
        assert value(timer.registers.work) == expected
    assert value(timer.registers.pc) == 1 and value(timer.registers.pulse) == 1
    assert value(serial.registers.pc) == 0

    transfer = dict(rst_n=1, run=1, serial_site=1, code=(7 << 17) | start_step,
                    constants=2, tx_data=0x8000)
    assert value(edge(serial, **transfer).tx_ready) == 1
    assert value(serial.registers.active) == 0
    edge(serial, **transfer, tx_valid=1)
    for bit in (1, 0):
        pins = edge(serial, **transfer, sample=1, din=bit)
        assert value(pins.serial) == bit and value(pins.rx_valid) == 0
    held = edge(serial, **transfer, parked=1)
    assert value(held.rx_valid) == 1 and value(held.rx_data) == 2
    assert value(edge(serial, **transfer, rx_ready=1).rx_valid) == 1
    assert value(serial.registers.rx_valid) == 0
    assert value(edge(timer).pulse) == 1 and value(timer.registers.pc) == 0


def delayed_transfers(f):
    row = (XFER << 17) | (1 << 14) | (1 << 11)
    for width in (1, 2, 8, 16):
        pe = sequencer(f)()
        edge(pe)
        inputs = dict(serial_site=1, run=1, rst_n=1, code=row, tx_valid=1,
                      constants=width | (1 << SerialMode.DELAY_SAMPLE))
        # Launch and the first shift precede the first delayed data sample.
        for _ in range(2):
            edge(pe, **inputs, rx_ready=1)
        for word in (0x5555, 0xAAAA, 0xFFFF):
            for i in reversed(range(width)):
                pins = edge(pe, **inputs, din=(word >> i) & 1, rx_ready=1)
                assert value(pins.tx_ready) == int(i == 1 or width == 1)
                assert value(pe.registers.rx_valid) == int(i == 0)
                assert value(pe.registers.fault) == 0
            assert value(pe.registers.rx_data) == word & ((1 << width) - 1)
        if width == 1:
            edge(pe, **inputs, din=0, rx_ready=0)
            assert value(pe.registers.rx_data) == value(pe.registers.rx_valid) == 1
            assert value(pe.registers.fault) == 1


def terminal_sample(f):
    for op in (SHIFT, XFER):
        for final_bit in (0, 1):
            pe = sequencer(f)()
            edge(pe)
            row = (op << 17) | (1 << 14) | (2 << 11) | (1 << 4)
            inputs = dict(serial_site=1, rst_n=1, run=1, code=row,
                          constants=2 | (1 << FrameFormat.END_ON_SAMPLE))
            edge(pe, **inputs, tx_valid=1, tx_data=0x8000 | (final_bit << 14))
            first = edge(pe, **inputs, events=1, sample=1)
            assert value(first.final_high) == 0
            for _ in range(3):
                hold = edge(pe, **inputs, events=1)
                assert value(pe.registers.bits_left) == 1
                assert value(hold.final_high) == final_bit
                tap = edge(feedback(f)(), active=1, release_high=1, final_high=final_bit)
                assert value(tap[5]) == 1 - final_bit
            edge(pe, **inputs, sample=1, din=1)
            assert value(pe.registers.pc) == value(pe.registers.rx_valid) == 1
            assert value(pe.registers.rx_data) == 1


def invalid_frames(f):
    conflict = (1 << SerialMode.NRZI) | (1 << SerialMode.MANCHESTER)
    for op in (SHIFT, XFER):
        operands = [0, 17, 31, 8 | conflict]
        if op == XFER:
            operands.append(8 | (1 << SerialMode.VARIABLE_WIDTH))
        for operand in operands:
            invalid = sequencer(f)()
            edge(invalid)
            pins = edge(invalid, rst_n=1, run=1, serial_site=1, code=(op << 17) | (1 << 14),
                        constants=operand, tx_valid=1, tx_data=0xa500)
            assert value(pins.tx_ready) == value(invalid.registers.active) == 0
            assert value(invalid.registers.fault) == 1

    # An uninitialized live operand is harmless while waiting for TX.
    pe = sequencer(f)()
    edge(pe)
    live = dict(rst_n=1, run=1, serial_site=1, code=(XFER << 17) | (1 << 14) | (3 << 2))
    edge(pe, **live, param_we=1, param_data=17)
    assert value(pe.registers.fault) == 0
    assert value(edge(pe, **live, tx_valid=1).tx_ready) == 0
    assert value(pe.registers.fault) == 1


def receive_alignment(f):
    for delayed in (0, 1):
        pe = sequencer(f)()
        edge(pe)
        shifts = [0] * 4
        row = (XFER << 17) | (1 << 14) | (1 << 11) | (3 << 2)

        def cycle(length=0, tx=0, din=0):
            pins = edge(pe, run=1, rst_n=1, serial_site=1, code=row, tx_valid=tx,
                        sample=1, din=din, constants=delayed << SerialMode.DELAY_SAMPLE,
                        param_we=bool(length), param_data=length)
            state = edge(endpoint(f)(), enabled=1, data=length, align=bool(length),
                         events=value(pins.frame_events), alignment=shifts[0],
                         active=shifts[1], pending=shifts[2], received=shifts[3])
            shifts[:] = [value(state[i:i+3]) for i in range(9, 21, 3)]

        cycle(length=7)
        cycle(tx=1)
        for i in range(7 + delayed):
            cycle(length=6 if i == 1 else 0, din=int(i == 6 + delayed))
        for length in (0, 5, 8):
            cycle(length=length)
            assert value(pe.registers.rx_valid) == 1
            word = edge(payload(f)(), raw=value(pe.registers.rx_data), fmt=0x81,
                        tx_shift=shifts[0], shift=shifts[3])
            assert value(word[16:]) == 0x40


def reader(f):
    pe = reader_events(f)(f.BitVector[4](15))
    assert value(edge(pe, route=30)) == value(pe.state) == 0
    local = dict(run=1, route=30, reserved=1)
    assert value(edge(pe, **local, taps=8, busy=1)) == 0
    assert value(edge(pe, **local, available=1)) == 0
    assert value(edge(pe, **local)) == 2
    assert value(edge(pe, **local)) == 0
    assert value(edge(pe, **local, taps=12, busy=1)) == 0
    assert value(edge(pe, **local, taps=12)) == 1
    assert value(edge(pe, **local, taps=12)) == 0
    assert value(edge(pe, **local, taps=0, error=1)) == 0
    assert value(edge(pe, packet_retry=1)) == 2


if __name__ == "__main__":
    for backend in (family.PyFamily(), family.SMTFamily()):
        reader(backend)
        logic(backend)
        temporal(backend)
        delayed_transfers(backend)
        terminal_sample(backend)
        invalid_frames(backend)
        receive_alignment(backend)
        print("PASS", type(backend).__name__, "stateful logic, timer and serial cycles")

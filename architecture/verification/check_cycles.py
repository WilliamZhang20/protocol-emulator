"""Exercise persistent PEak instances across clock edges without the RTL adapters."""
from peak import family

from architecture.logic_pe.tile import paired_tile
from architecture.sequencer.execute import sequencer
from architecture.sequencer.registers import WIDTH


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


if __name__ == "__main__":
    for backend in (family.PyFamily(), family.SMTFamily()):
        logic(backend)
        temporal(backend)
        print("PASS", type(backend).__name__, "stateful logic, timer and serial cycles")

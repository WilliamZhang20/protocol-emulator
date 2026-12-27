"""Observe the serial output as a WS281x receiver, independently of the SPI peer."""
import os
from pathlib import Path

import cocotb
from cocotb.triggers import FallingEdge

from . import test_chip as chip
from .runner import load, run_test


@cocotb.test()
async def ws281x(dut):
    stem = str(chip.COMPILED / f'spi.{chip.CONTRACT}')
    vector, interface, plan = load(stem)
    port = chip.port_for(chip.ChipPort, stem)(dut, vector, interface)
    # Retune the serial clock from 16 to 10 cycles per bit.
    base = 8*64+48 if chip.TEMPORAL else 11*64+46
    for offset in (base, base+2):
        entry, = [w for w in port.load_seq['load'] if w.get('addr') == 4096+offset]
        assert entry['value'] == 8
        entry['value'] = 5
    # GRID12's serial output idles high. Invert pad 2 and the transmitted
    # data so the physical wire stays low between transactions.
    if chip.TEMPORAL:
        pad, = [w for w in port.load_seq['load'] if w.get('addr') == 4096 + 881]
        assert pad['value'] == 0x15
        pad['value'] |= 0x20
    test = plan['tests'][0]
    # GRB on the wire. Six SPI bit periods per symbol, high for two or four.
    bits = ''.join('111100' if b == '1' else '110000' for b in f'{0x34A5C7:024b}')
    data = [0] * 40 + list(int(bits, 2).to_bytes(18, 'big')) + [0] * 40
    wire_data = data
    if chip.TEMPORAL:
        data = [b ^ 255 for b in data]
    replies = [0] * len(data)
    test['peers'][0]['args']['replies'] = replies
    test['steps'][0].update(args={'data': data}, expect=replies)
    test['steps'][1].update(count=len(data), expect=wire_data)
    test['steps'] = test['steps'][:2] + [dict(op='wait', cycles=3200, line=0)]
    samples = bytearray()

    async def capture():
        while True:
            await FallingEdge(dut.clk)
            if dut.rst_n.value == 1:
                samples.append(int(dut.uio_out.value[6]) if dut.uio_oe.value[6] == 1 else 0)

    monitor = cocotb.start_soon(capture())
    try:
        await run_test(dut, port, interface, plan, test)
    finally:
        monitor.cancel()
    Path(os.environ['SIGROK_CAPTURE']).write_bytes(samples)

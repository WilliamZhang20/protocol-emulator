"""Optional pin-level stress cases for the individual GRID15 example images."""
import math
import os
import random
import zlib
from unittest.mock import patch

import cocotb
from cocotb.triggers import ClockCycles

from cocotb_tests import test_chip as chip, test_mesh_compiled as mesh
from peers.ethernet import EthernetStation
from peers.uart import UartDevice


def image(name):
    return str(chip.COMPILED / f'{name}.{chip.CONTRACT}')


class EdgeSchedule:
    """Quantize perturbed absolute half-bit boundaries once per receiver clock.

    The peer runs on falling edges. Only digital sample sequences are modeled.
    Keep the phase accumulator across all three tests in a sweep trial.
    """

    def __init__(self, ppm, jitter_ns, phase, seed):
        self.period = 25 * (1 + ppm / 1e6)
        self.jitter = jitter_ns
        self.phase = phase
        self.random = random.Random(seed)
        self.time = self.last = 0

    def duration(self, clocks):
        self.time += clocks
        offset = self.random.uniform(-self.jitter, self.jitter)
        edge = math.floor((self.time*self.period + self.phase + offset)/20 + 0.5)
        duration = edge - self.last
        self.last = edge
        assert duration > 0
        return duration


@cocotb.test()
async def ethernet_margin(dut):
    ppm = int(os.getenv('ETH_PERIOD_PPM', '0'))
    jitter = int(os.getenv('ETH_JITTER_NS', '5'))
    seed = int(os.getenv('ETH_SEED', '441'))
    size = int(os.getenv('ETH_FRAME_BYTES', '0'))
    assert abs(ppm) <= 1000 and 0 <= jitter <= 10
    assert size == 0 or 60 <= size <= 1514
    stem = image('ethernet_rx')
    vector, interface, plan = mesh.load(stem)
    assert plan['clock_hz'] == 50_000_000
    factory = chip.port_for(chip.ChipPort, stem)
    original = EthernetStation._drive_clocks
    failures = []

    async def hold(peer, state, clocks):
        await original(peer, state, schedule.duration(clocks))

    phases = [0, 8, -8] if size else [(i - 3.5)*20/8 for i in range(8)]
    with patch.object(EthernetStation, '_hold', hold):
        for i, phase in enumerate(phases):
            schedule = EdgeSchedule(ppm, jitter, phase, 2026 + phase if size else seed + i)
            if size:
                frame = random.Random(311 + size).randbytes(size)
                test = plan['tests'][0]
                test['steps'][0]['bytes'] = list(frame)
                test['steps'][1]['expect']['data'] = list(frame + zlib.crc32(frame).to_bytes(4, 'little'))
                errors = []
                try:
                    await mesh.run_test(dut, factory(dut, vector, interface), interface, plan, test)
                except mesh.Failure as exc:
                    errors.append(str(exc))
            else:
                errors = await chip.run_program(dut, stem, factory)
            dut._log.info('period=%d ppm jitter=%d ns phase=%g ns failures=%d',
                          ppm, jitter, phase, len(errors))
            failures.extend(errors)
    assert not failures, f'{len(failures)} failed checks, first: {failures[0][:240]}'


async def noisy_tx(peer):
    """Flip one sample at the midpoint of every start, data and stop bit."""
    assert peer.bit == 64 and peer.parity == 'none'
    line = (peer.tx_pad, peer.name)
    while True:
        while not peer.outbox:
            await ClockCycles(peer.dut.clk, 8)
        byte = peer.outbox.pop(0)
        for bit in [0, *[(byte >> i) & 1 for i in range(8)], 1]:
            peer.bus.drive[line] = bit
            await ClockCycles(peer.dut.clk, 32)
            peer.bus.drive[line] = 1-bit
            await ClockCycles(peer.dut.clk, 1)
            peer.bus.drive[line] = bit
            await ClockCycles(peer.dut.clk, 31)
        del peer.bus.drive[line]


@cocotb.test()
async def uart_margin(dut):
    stem = image('uart')
    with patch.object(UartDevice, '_transmit', noisy_tx):
        failures = await chip.run_program(dut, stem, chip.port_for(chip.ChipPort, stem))
    assert not failures, failures

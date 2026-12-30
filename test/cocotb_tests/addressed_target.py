"""Run controller transactions against freshly compiled .flow endpoint images."""
import json
import os
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import cocotb
from cocotb.triggers import ClockCycles, ReadOnly, RisingEdge

from architecture.mesh.fabric import TILES
from architecture.verification.host_load import CONTRACT, REVISION, load_sequence
from cocotb_tests import runner, test_chip as chip
from peers.i2c_controller import I2cController
from peers.i3c_controller import I3cController


async def exercise(dut, name, address, scl, sda, min_ack_wait=0, takeover=False):
    prefix = Path(os.environ['ADDRESSED_IMAGE_DIR']) / name
    image = prefix.with_suffix('.bin').read_bytes()
    dma = json.loads(prefix.with_suffix('.json').read_text())
    timing = dma.pop('timing', None)
    interface = dict(contract=CONTRACT, layout=TILES, revision=REVISION,
                     dma_buffers=dma, streams={v['buffer']: dict(port=k) for k, v in dma.items()})
    vectors = chip.ROOT / 'architecture/verification/vectors'
    checked = timing is not None
    duplex = checked and 'reader' in dma
    suite = 'regressions/i3c_checked_write' if checked else 'compiled_sw/i2c_target_rw'
    base = 0x44 if checked else 0x90
    plan = json.loads((vectors / f'{suite}.{CONTRACT}.plan.json').read_text())
    plan['pins'] = dict(scl=scl, sda=sda)
    if duplex:
        # Queue a write and a read before releasing the controller so SDA
        # ownership changes at a repeated START with no host intervention.
        plan['tests'] = plan['tests'][:2]
        reply_bytes = list(range(256)) * 4 if name == 'sdr-alt' else [0xa5, 0x3c, 0x81]
        for test, reply in zip(plan['tests'], (reply_bytes, [0])):
            write, status, *packets = test['steps']
            status['expect'] += [0, *reply]
            status['count'] = len(status['expect'])
            preload = dict(line=write['line'], op='write', target=dict(stream='reply'), bytes=reply)
            read = dict(line=write['line'], op='write', target=dict(peer='ctl'), bytes=[0x45] + [0] * len(reply))
            test['steps'] = [preload, write, read, status, *packets]
    if takeover:
        # An empty reader must reject a read while still accepting writes.
        full, empty = plan['tests']
        preload, write, read, status, *packets = full['steps']
        full['name'] = 'controller ends early, resumes, then receives a NACK after drain'
        first = dict(read, bytes=[0x45, 0])
        rest = dict(read, bytes=[0x45, 0, 0])
        expected = [0, 0xa5, 0, 0x3c, 0x81, 1, 0, 0, 0, 0]
        full['steps'] = [preload, first, rest, dict(first), write,
                         dict(status, count=len(expected), expect=expected), *packets]
        empty['name'] = 'unarmed read NACK'
        empty['steps'] = [dict(first), dict(status, count=1, expect=[1])]
    if name in ('alternate', 'remap'):
        # Reject each single-bit address mismatch before a valid write.
        test = plan['tests'][2 if checked else 3]
        steps = test['steps']
        extra = []
        for bit in range(2, 8):
            message = deepcopy(steps[0])
            message['bytes'][0] = base ^ (1 << bit)
            extra.append(message)
            if not checked:
                extra.append(deepcopy(steps[1]))
        if checked:
            steps[3]['expect'][:0] = [1] * len(extra)
            steps[3]['count'] += len(extra)
        steps[:0] = extra
    for test in plan['tests']:
        args = test['peers'][0]['args']
        args.update(scl=dict(pin=scl), sda=dict(pin=sda))
        if checked:
            assert timing['clock_hz'] == 50_000_000
            assert timing['address_half_cycles'] == timing['ack_high_cycles']
            args.update(half=timing['address_half_cycles'], hold=timing['address_data_hold_cycles'],
                        write_half=timing['write_min_half_cycles'])
            if duplex:
                args['payload_half'] = timing['read_min_half_cycles']
        else:
            args['min_ack_wait'] = min_ack_wait
        for step in test['steps']:
            target = step.get('target', {})
            if target.get('stream') == 'reply':
                target['stream'] = dma['reader']['buffer']
            if 'peer' in target and step['op'] == 'write':
                word = step['bytes'][0]
                step['bytes'][0] = (address << 1) ^ (word ^ base)
        dut._log.info('%s %s', name, test['name'])
        port = chip.ChipPort(dut, int.from_bytes(image, 'little'), interface)
        port.load_seq = load_sequence(image, interface)
        await runner.run_test(dut, port, interface, plan, test)


@cocotb.test()
async def addressed(dut):
    await exercise(dut, 'i2c', 0x48, 0, 1)
    await exercise(dut, 'alternate', 0x31, 2, 3)
    # 4 us from SCL fall at 50 MHz, including the controller's 40 low cycles.
    release = I2cController._scl_high

    async def check_release(peer):
        waited = await release(peer)
        assert waited in (0, 160), f'unexpected SCL hold of {waited} extra clocks'
        return waited

    with patch.object(I2cController, '_scl_high', check_release):
        await exercise(dut, 'stretch', 0x48, 0, 1, 160)


async def checked_scenario(dut, name, address, scl, sda, duplex):
    send = I3cController._send
    observed = []

    async def sample(peer, word):
        ack = (word >> 1) == address and (duplex or not word & 1)
        read = ack and bool(word & 1)
        fall = 18 * peer.half - 1
        for cycle in range(fall + 5):
            await RisingEdge(dut.clk)
            await ReadOnly()
            # SDA must remain stable over the entire ninth high phase.
            if fall - peer.half <= cycle < fall:
                assert peer.bus.level(peer.scl)
                assert peer.bus.level(peer.sda) == (not ack)
                assert peer.bus.chip_driven(peer.sda) == ack
            if fall <= cycle <= fall + 4:
                assert peer.bus.chip_driven(peer.sda) == (read and cycle == fall + 4)
        observed.append(read)

    async def monitor(peer, word):
        cocotb.start_soon(sample(peer, word))
        return await send(peer, word)

    # Insert the fractional clock every sixth data bit for 12 MHz writes.
    with patch.dict(os.environ, I3C_OFFSET='0'), patch.object(I3cController, '_send', monitor):
        await exercise(dut, name, address, scl, sda)
    assert observed and sum(observed) == (2 if duplex else 0)


@cocotb.test()
async def addressed_odd(dut):
    await checked_scenario(dut, 'checked', 0x22, 0, 1, False)
    await checked_scenario(dut, 'remap', 0x59, 2, 3, False)


@cocotb.test()
async def addressed_sdr(dut):
    await checked_scenario(dut, 'sdr', 0x22, 0, 1, True)
    await checked_scenario(dut, 'sdr-alt', 0x59, 2, 3, True)


@cocotb.test()
async def addressed_takeover(dut):
    bit = I3cController._bit

    async def turnaround(peer, level, *, check_edge=False):
        if peer.half != 5 or not check_edge:
            return await bit(peer, level, check_edge=check_edge)
        # Data bits are push-pull. A high T-bit must leave SDA free for the
        # controller. Check OE directly because a wired AND masks contention.
        await ClockCycles(dut.clk, peer.half)
        await peer._high()
        more = peer.bus.level(peer.sda)
        tails.append(more)
        assert peer.bus.chip_driven(peer.sda) == (not more)
        for cycle in range(peer.half):
            if len(tails) == 1 and cycle == abort_at:
                peer._drive(peer.sda, 0)
            if more:
                assert not peer.bus.chip_driven(peer.sda)
            await RisingEdge(dut.clk)
        sample = peer.bus.level(peer.sda)
        peer._drive(peer.scl, 0)
        return sample

    with patch.object(I3cController, '_bit', turnaround):
        for abort_at in range(1, 5):
            tails = []
            await exercise(dut, 'sdr', 0x22, 0, 1, takeover=True)
            assert tails == [1, 1, 0]

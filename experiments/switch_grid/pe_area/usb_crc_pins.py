"""Exercise both CRC engines through USB pins on the five-shifter chip."""
from unittest.mock import patch

import cocotb
from cocotb.triggers import RisingEdge
import peers
from peers.usb import UsbHost, packet_bytes, IN
from cocotb_tests import test_chip as chip, test_mesh_compiled as mesh


class RetryHost(UsbHost):
    """Send damaged transactions before releasing the original good one."""

    def tasks(self):
        self.pending = []
        return super().tasks() + [self.retry()]

    def write(self, data):
        self.pending.append(packet_bytes(data))

    async def retry(self):
        while not self.pending or (self.pending[0][0] != IN and len(self.pending) < 2):
            await RisingEdge(self.dut.clk)
        timeout, self.timeout = self.timeout, 0
        # Flip each CRC5 bit after encoding. OUT also gets a valid token
        # followed by data with a flipped CRC16 bit.
        pid = self.pending[0][0]
        invalid = [[pid, 6, 1], [pid, 5, 2], [pid, 127, 15],
                   [0xE1 if pid == IN else IN, 5, 1]]
        for bit in range(-len(invalid), 5 + (len(self.pending) == 2)):
            damaged = [packet.copy() for packet in self.pending]
            if bit < 0:
                damaged[0] = packet_bytes(invalid[bit])
            elif bit < 5:
                damaged[0][-1] ^= 1 << (3 + bit)
            else:
                damaged[1][-1] ^= 1
            self.outbox.extend(damaged)
            idle = 0
            while idle < (timeout + self.idle) * self.bit:
                await RisingEdge(self.dut.clk)
                if self.chip_drives(self.dp) or self.chip_drives(self.dm):
                    raise AssertionError(f'device drove the bus after corruption case {bit}')
                idle = 0 if self.outbox or self.sending else idle + 1
        self.timeout = timeout
        self.outbox.extend(self.pending)


@cocotb.test()
async def usb_crc_retry(dut):
    for name in ('usb_device_in', 'usb_device'):
        stem = str(chip.COMPILED / f'{name}.{chip.CONTRACT}')
        vector, interface, plan = mesh.load(stem)
        assert interface['fabric']['aux_crc_bits'] == 32
        port = chip.port_for(chip.ChipPort, stem)(dut, vector, interface)
        test = plan['tests'][0]
        # Retain the original arm, transaction and expected reply. The RX
        # log now also contains intentionally corrupted packets.
        end = next(i for i, step in enumerate(test['steps']) if step['op'] == 'read')
        test['steps'] = test['steps'][:end + 1]
        with patch.dict(peers.KINDS, usb_host=RetryHost):
            await mesh.run_test(dut, port, interface, plan, test)
        dut._log.info('%s rejected corrupted packets and answered the retry', name)

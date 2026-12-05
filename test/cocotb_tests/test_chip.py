"""The mesh chip at its pins (FABRIC_REORG.md step 6): every compiled program
(experiments/grid_fabric/reorg/compiled/*.plan.json) loaded and run through
the Tiny Tapeout pins only, so the same test runs on the RTL and on the
gate-level netlist (AGENTS.md).

The host side is test_mesh_compiled's runner with a port that speaks the
chip's host link (src/host_interface.v): ui = data, uio[4:2] = command, uio[1]
= strobe, uo = the last read byte. Configuration bytes, SRAM, stream
descriptors, flags, events and parameters are all addresses. The protocol
pads are uio 0, 5, 6, 7 (mesh pads 0-3), wired-AND with the peers and
pulled up. A program compiled with split pads (mesh.json 'narrow') runs
the link in nibble mode: ui[3:0]/uo[3:0] carry the link, and split pad
k = 4-7 reads ui[k] and drives uo[k]. Its test plan names the two sides
apart (compiler hardware/chip_pins.py): pin k is the input ui[k], which
peers drive, and pin k + 4 the chip's output uo[k].
"""
import os
from pathlib import Path

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, Lock, RisingEdge, Timer

from cocotb_tests.test_compiled import Failure
from cocotb_tests.test_mesh_compiled import run_program

ROOT = Path(__file__).resolve().parents[2]
COMPILED = Path(os.environ.get('CHIP_COMPILED', ROOT / 'experiments/grid_fabric/reorg/compiled'))


def pe_held_cells():
    """The chip's PE-held cells: {cell: first register} for each shifter
    (tile word w is register w + 1) and CRC (register w), whose registers
    the host writes over the parameter port. Read from mesh.v's kind()
    table, the one place the chip's cell kinds are set; a table that cannot
    be read fails loudly instead of silently skipping the register writes."""
    import re
    src = (ROOT / 'src/mesh.v').read_text()
    body = re.search(r'function integer kind\(.*?endfunction', src, re.S)
    assert body, 'src/mesh.v: no kind() function'
    out = {}
    for cells, name in re.findall(r'^\s*([\d,\s]+):\s*kind = (\w+);', body.group(0), re.M):
        first = {'SHIFTER': 1, 'CRC': 0}.get(name)
        if first is not None:
            for c in cells.split(','):
                out[int(c)] = first
    assert out.get(6) == 0 and 3 <= sum(v == 1 for v in out.values()) <= 4 and \
        len(out) == 1 + sum(v == 1 for v in out.values()), \
        f'unexpected PE-held cells {out}'
    return out


PE_HELD = pe_held_cells()
CONTRACT = os.environ.get('CHIP_CONTRACT', 'mesh_3x5_edgeio_c')
PAD_PINS = [0, 5, 6, 7]         # uio bit of mesh pads 0-3
CFG, CTL = 0x1000, 0x2000
NARROW = 0x08                   # CTRL[3]: nibble mode
STROBE_HIGH, STROBE_LOW, READ_WAIT = 4, 3, 6


class ChipBus:
    """The chip's protocol pads, addressed by logical pad: 0-3 the uio pads;
    in nibble mode 4-7 the split pads' inputs ui[4:7] (peers drive them)
    and 8-11 their outputs uo[4:7] (the chip drives them); otherwise 4-7 are
    not bonded (read high). uio_in carries both the pads and the host link."""

    def __init__(self, dut, wires, link):
        self.dut, self.link = dut, link
        self.wires = {to: source for source, to in wires}
        self.drive = {}
        self.npads = 12                     # logical pads (class notes)

    def _chip(self, pad):
        if pad >= len(PAD_PINS):
            if not self.link.narrow or pad < 8:
                return 1, False                    # unbonded, or a split pad's input side
            out = str(self.dut.uo_out.value)[11 - pad]
            if out not in '01':
                raise Failure(f'split pad output {pad} (uo[{pad - 4}]) is driven with an unknown value')
            return int(out), True
        bit = PAD_PINS[pad]
        oe, out = str(self.dut.uio_oe.value)[7 - bit], str(self.dut.uio_out.value)[7 - bit]
        if oe == '1':                       # an unknown enable (before reset) drives nothing
            if out not in '01':
                raise Failure(f'pad {pad} (uio[{bit}]) is driven with an unknown value')
            return int(out), True
        return 1, False

    def chip_driven(self, pad):
        return self._chip(self.wires.get(pad, pad))[1]

    def driven(self, pad):
        pad = self.wires.get(pad, pad)
        return self._chip(pad)[1] or any(p == pad for p, _ in self.drive)

    def level(self, pad):
        pad = self.wires.get(pad, pad)
        return min([self._chip(pad)[0], *(v for (p, _), v in self.drive.items() if p == pad)])

    def pads(self):
        return sum(self.level(p) << PAD_PINS[p] for p in range(len(PAD_PINS)))

    def split_in(self):
        """ui[7:4]: the split pads' inputs (logical pads 4-7), as the peers
        and wires drive them."""
        return sum(self.level(pad) << (pad - 4) for pad in range(4, 8))

    async def run(self):
        while True:
            await FallingEdge(self.dut.clk)
            await Timer(1, unit='ns')
            self.link.apply()


class Link:
    """The host link's pins; uio_in is written whole from here."""

    def __init__(self, dut):
        self.dut, self.op, self.strobe, self.bus = dut, 0, 0, None
        self.data, self.narrow = 0, False

    def apply(self):
        pads = self.bus.pads() if self.bus else sum(1 << b for b in PAD_PINS)
        self.dut.uio_in.value = pads | self.op << 2 | self.strobe << 1
        if self.narrow:
            split = self.bus.split_in() if self.bus else 0xf
            self.dut.ui_in.value = split << 4 | self.data & 0xf
        else:
            self.dut.ui_in.value = self.data


class ChipPort:
    """test_mesh_compiled's host port, over the chip's pins."""

    def __init__(self, dut, vector, interface):
        self.dut, self.vector, self.interface = dut, vector, interface
        self.link, self.addr, self.got = Link(dut), None, {}
        self.lock, self.held_queues, self.feeders = Lock(), {}, []
        self.host_streams = {s['cell']: name for name, s in interface['streams'].items() if s['port'] == 'host'}

    def bus(self, wires):
        self.link.bus = ChipBus(self.dut, wires, self.link)
        return self.link.bus

    def tasks(self):
        return [self._receive()] if self.host_streams else []

    async def _receive(self):
        """Receive streams outside the word network, over the pins: poll the
        receive registers (CTL 0x22/0x23), read each full one at 0x30 + cell
        (the read empties it); an overrun (0x24/0x25) lost a byte."""
        for name in self.host_streams.values():
            self.got.setdefault(name, [])
        while True:
            # Poll only bytes that contain host-serviced cells. This is the
            # real host-service policy exercised by the fast-poll RX test;
            # SLOW_HOST_RX_POLL retains the four-register diagnostic path.
            status_addrs = sorted({0x22 + cell // 8 for cell in self.host_streams})
            if os.environ.get('SLOW_HOST_RX_POLL'):
                status_addrs = [0x22, 0x23]
            status = {addr: await self.read(CTL + addr) for addr in status_addrs}
            full = sum(value << (8 * (addr - 0x22)) for addr, value in status.items())
            for cell, name in self.host_streams.items():
                if full >> cell & 1:
                    self.got[name].append(await self.read(CTL + 0x30 + cell))
            over_addrs = [addr + 2 for addr in status_addrs]
            over_bytes = {addr: await self.read(CTL + addr) for addr in over_addrs}
            over = sum(value << (8 * (addr - 0x24)) for addr, value in over_bytes.items())
            if any(over >> c & 1 for c in self.host_streams):
                raise Failure('a receive register overran: the host read too slowly for the line')

    async def command(self, op, data=0):
        if self.link.narrow and data > 0xf:
            await self._strobe(6, data >> 4)             # the high nibble first
            data &= 0xf
        await self._strobe(op, data)

    async def _strobe(self, op, data):
        dut = self.dut
        await FallingEdge(dut.clk)
        self.link.data = data; self.link.op = op; self.link.strobe = 1; self.link.apply()
        await ClockCycles(dut.clk, STROBE_HIGH)
        await FallingEdge(dut.clk)
        self.link.strobe = 0; self.link.apply()
        await ClockCycles(dut.clk, STROBE_LOW)

    async def at(self, addr):
        if self.addr is None or self.addr >> 8 != addr >> 8:
            await self.command(1, addr >> 8)
        if self.addr != addr:
            await self.command(0, addr & 0xff)
        self.addr = addr

    async def write(self, addr, value):
        async with self.lock:               # a host-fed stream shares the link
            await self._write(addr, value)

    async def _write(self, addr, value):
        if addr == CTL and self.link.narrow:
            value |= NARROW                               # CTRL writes keep nibble mode
        await self.at(addr)
        await self.command(2, value & 0xff)
        self.addr = addr + 1

    async def read(self, addr):
        async with self.lock:
            await self.at(addr)
            await self.command(3)
            self.addr = addr + 1
            await ClockCycles(self.dut.clk, READ_WAIT)
            if not self.link.narrow:
                return int(self.dut.uo_out.value)
            lo = int(self.dut.uo_out.value) & 0xf
            await self._strobe(6, 0)                      # the read view's high half
            return (int(self.dut.uo_out.value) & 0xf) << 4 | lo

    async def start(self):
        dut = self.dut
        dut.ena.value = 1; dut.ui_in.value = 0; dut.rst_n.value = 0
        self.link.narrow = False; self.link.data = 0
        self.link.apply()
        await ClockCycles(dut.clk, 4)
        await FallingEdge(dut.clk); dut.rst_n.value = 1
        await ClockCycles(dut.clk, 2)
        self.addr = None
        if self.interface.get('narrow'):
            await self.write(CTL + 0x00, NARROW | 0x02)     # nibble mode, still held
            self.link.narrow = True
        nbytes = (self.vector.bit_length() + 7) // 8
        for b in range(nbytes):
            byte = self.vector >> (8 * b) & 0xff
            if byte:
                await self.write(CFG + b, byte)
        await self.write(CTL + 0x00, 0)                  # release the hold: the mesh loads its tiles
        for _ in range(16):
            if await self.read(CTL + 0x01) & 0x80:
                break
        else:
            raise Failure('the mesh did not finish loading its configuration')
        # PE-held settings: a shifter's and a CRC's tile words go to their
        # registers over the parameter port, now the mesh has loaded and
        # before it runs (cleared by the release: zero words are skipped).
        for cell, first in PE_HELD.items():
            for w in range(8 if first == 0 else 6):
                word = self.vector >> (cell * 512 + 368 + 16 * w) & 0xffff
                if word:
                    await self.param(cell, first + w, word)

    async def mem(self, addr, data=None):
        if data is None:
            return await self.read(addr)
        await self.write(addr, data)

    async def _pair(self, reg, value):
        await self.write(CTL + reg, value & 0xff)
        await self.write(CTL + reg + 1, value >> 8 & 0x7)

    async def open_writer(self, base, capacity):
        await self._pair(0x08, base); await self._pair(0x0A, capacity)
        await self.write(CTL + 0x0C, 0)

    async def run(self):
        await self.write(CTL + 0x00, 1)

    async def send(self, base, length):
        await self._pair(0x02, base); await self._pair(0x04, length)
        await self.write(CTL + 0x06, 0)

    async def reader_finished(self):
        status = await self.read(CTL + 0x01)
        return bool(status & 0x20 or not status & 0x40)

    async def written(self):
        while True:                                       # the two bytes are read apart: retry a carry
            hi = await self.read(CTL + 0x0E)
            lo = await self.read(CTL + 0x0D)
            if await self.read(CTL + 0x0E) == hi:
                return hi << 8 | lo

    async def packet_head(self):
        """(end, err) of the oldest received packet (host_interface register 07,
        1E/1F), or None."""
        st = await self.read(CTL + 0x07)
        if st & 0x40:
            raise Failure('more than four received packets waited for the host (descriptor overflow)')
        if not st & 0x07:
            return None
        lo = await self.read(CTL + 0x1E)
        hi = await self.read(CTL + 0x1F)
        return hi << 8 | lo, st >> 7

    async def packet_pop(self):
        await self.write(CTL + 0x07, 0)

    async def flag(self, index):
        reg = 0x10 + index // 8 if index < 64 else 0x26     # flags 64-71: the edge io units'
        return await self.read(CTL + reg) >> index % 8 & 1

    async def clear(self):
        async with self.lock:
            await self.command(5)

    async def fire(self, index):
        async with self.lock:
            await self.command(4, 1 << index)

    async def param(self, cell, addr, value):
        async with self.lock:               # the four writes are one parameter write
            await self._write(CTL + 0x18, cell); await self._write(CTL + 0x19, addr)
            await self._write(CTL + 0x1A, value & 0xff)
            await self._write(CTL + 0x1B, value >> 8 & 0xff)    # this write writes the parameter

    def held(self, name, cell, data):
        """A host-fed stream (test_mesh_compiled MeshPort.held) over the
        pins: poll the holding registers' occupancy (CTL 0x20/0x21) and
        write the next byte to parameter register 7 when it is clear."""
        if name not in self.held_queues:
            self.held_queues[name] = []
            self.feeders.append(cocotb.start_soon(self._feed(self.held_queues[name], cell)))
        self.held_queues[name].extend(data)

    async def _feed(self, queue, cell):
        while True:
            if not queue:
                await RisingEdge(self.dut.clk)
                continue
            if not await self.read(CTL + 0x20 + cell // 8) >> cell % 8 & 1:
                await self.param(cell, 7, queue.pop(0))


# Under gate-level simulation (GATES=yes) a subset that still covers every
# path: the host link and configuration (all), SRAM streams both ways
# (uart), the autonomous wire-timed target (i2c_target) and the
# host-sequenced function (spi, without the host-delay repeat), and the
# host-fed holding and receive registers (uart_pair_tx, uart_pair_rx), and
# three shifters at once (uart_trio: A3H's shifter in cell 0), and three
# UART receivers at once, which A3H's switches cannot route (compiler
# circt/arch_study/README.md).
GL_PROGRAMS = ('i2c_target', 'spi', 'uart', 'usb', 'uart_pair_tx', 'uart_pair_rx', 'uart_trio', 'combo_srx23_srx64_srx37')
# Keep explicit experiments selectable with CHIP_PROGRAM, but out of the
# pass-required product regression: I3C pin support is incomplete, and fast12
# is the characterized 4.167-Mbaud overrun point (above the tested service
# envelope). They remain diagnostics, not silently passing product claims.
EXPERIMENTAL_PROGRAMS = {'i3c_sdr_target', 'streams_rx2_32_fast12'}
# Programs whose source tests run for tens of milliseconds (Ethernet's three
# 16 ms link sessions per call): no host-delay replay at the chip's pins.
# The replay runs at the mesh's pins (test/Makefile.mesh, SIM=verilator).
LONG_PROGRAMS = ('ethernet_tx_coded',)


@cocotb.test()
async def chip_compiled_programs(dut):
    only = os.environ.get('CHIP_PROGRAM')
    gl = os.environ.get('GATES') == 'yes'
    stems = sorted(str(p)[:-len('.plan.json')] for p in COMPILED.glob(f'*.{CONTRACT}.plan.json'))
    names = [only] if only else GL_PROGRAMS if gl else None
    if names:
        stems = [s for s in stems if Path(s).name.split('.')[0] in names]
    elif not os.environ.get('INCLUDE_EXPERIMENTAL_PROGRAMS'):
        stems = [s for s in stems if Path(s).name.split('.')[0] not in EXPERIMENTAL_PROGRAMS]
    assert stems, f'no compiled programs for {CONTRACT} in {COMPILED}'
    failures = []
    for stem in stems:
        failures += await run_program(dut, stem, ChipPort,
                                      host_delay=not gl and Path(stem).name.split('.')[0] not in LONG_PROGRAMS)
    assert not failures, failures

"""The mesh chip at its pins (FABRIC_REORG.md step 6): every compiled program
(experiments/grid_fabric/reorg/compiled/*.plan.json) loaded and run through
the Tiny Tapeout pins only, so the same test runs on the RTL and on the
gate-level netlist (AGENTS.md).

The host side is test_mesh_compiled's runner with a port that speaks the
chip's host link (src/host_interface.v): ui = data, uio[4:2] = command, uio[1]
= strobe, uo = the last read byte. Configuration bytes, SRAM, stream
descriptors, flags, events and parameters are all addresses. The protocol
pads are uio 0, 5, 6, 7 (mesh pads 0-3), wired-AND with the peers and
pulled up.
"""
import os
from pathlib import Path

import cocotb
from cocotb.utils import get_sim_time
from cocotb.triggers import ClockCycles, FallingEdge, Lock, RisingEdge, Timer

from cocotb_tests.test_compiled import Failure
from cocotb_tests.test_mesh_compiled import run_program

ROOT = Path(__file__).resolve().parents[2]
_src_dir = Path(os.environ.get('SRC_DIR', ROOT / 'src')).resolve()
RTL_ROOT = Path(os.environ.get('CHIP_RTL_ROOT', _src_dir.parent if _src_dir.name == 'src' else ROOT))
COMPILED = Path(os.environ.get(
    'CHIP_COMPILED_DIR', ROOT / 'experiments/grid_fabric/reorg/compiled'))


def pe_held_cells():
    """The chip's PE-held cells: {cell: first register} for each shifter
    (tile word w is register w + 1) and CRC (register w), whose registers
    the host writes over the parameter port. Read from mesh.v's kind()
    table, the one place the chip's cell kinds are set; a table that cannot
    be read fails loudly instead of silently skipping the register writes."""
    import re
    src = (RTL_ROOT / 'src/mesh.v').read_text()
    body = re.search(r'function integer kind\(.*?endfunction', src, re.S)
    assert body, 'src/mesh.v: no kind() function'
    out = {}
    crc_cells = []
    for cells, name in re.findall(r'^\s*([\d,\s]+):\s*kind = (\w+);', body.group(0), re.M):
        first = {'SHIFTER': 1, 'CRC': 0}.get(name)
        if name == 'CRC':
            crc_cells.extend(int(c) for c in cells.split(','))
        if first is not None:
            for c in cells.split(','):
                out[int(c)] = first
    if not crc_cells:
        # Parameterized generic resource maps encode the built-in kinds in
        # KINDS, with LOGIC and NONE masks overriding those two-bit fields.
        def parameter(name, width):
            match = re.search(
                rf'parameter\s+\[\d+:0\]\s+{name}\s*=\s*{width}\x27d(\d+)', src)
            assert match, f'src/mesh.v: missing {name} resource-map parameter'
            return int(match.group(1))
        kinds = parameter('KINDS', 36)
        logic = parameter('LOGIC_MASK', 18)
        none = parameter('NONE_MASK', 18)
        for cell in range(18):
            if none >> cell & 1 or logic >> cell & 1:
                continue
            kind = kinds >> (2 * cell) & 3
            if kind == 2:
                out[cell] = 1
            elif kind == 3:
                out[cell] = 0
                crc_cells.append(cell)
    cols_match = re.search(r'localparam\s+N\s*=\s*\d+\s*,\s*COLS\s*=\s*(\d+)', src)
    cols = int(os.environ.get('CHIP_COLS', cols_match.group(1) if cols_match else '5'))
    adjacent_shifter = any(
        abs(crc - sh) == 1 and
        crc // cols == sh // cols
        for crc in crc_cells for sh, first in out.items() if first == 1
    )
    assert len(crc_cells) == 1 and adjacent_shifter and \
        3 <= sum(v == 1 for v in out.values()) <= 4 and \
        len(out) == 1 + sum(v == 1 for v in out.values()), \
        f'unexpected PE-held cell kinds {out}; CRC cells={crc_cells}'
    return out


PE_HELD = pe_held_cells()
CONTRACT = os.environ.get('CHIP_CONTRACT', 'mesh_3x5_sh4tc5_win')
PAD_PINS = [0, 5, 6, 7]         # uio bit of mesh pads 0-3
CFG, CTL = 0x1000, 0x2000
STROBE_HIGH, STROBE_LOW, READ_WAIT = 4, 3, 6


class ChipBus:
    """The chip's protocol pads, addressed by logical pad (0-7; 4-7 are not
    bonded and read high). uio_in carries both the pads and the host link."""

    def __init__(self, dut, wires, link):
        self.dut, self.link = dut, link
        self.wires = {to: source for source, to in wires}
        self.drive = {}

    def _chip(self, pad):
        if pad >= len(PAD_PINS):
            return 1, False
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

    async def run(self):
        while True:
            await FallingEdge(self.dut.clk)
            await Timer(1, unit='ns')
            self.link.apply()


class Link:
    """The host link's pins; uio_in is written whole from here."""

    def __init__(self, dut):
        self.dut, self.op, self.strobe, self.bus = dut, 0, 0, None

    def apply(self):
        pads = self.bus.pads() if self.bus else sum(1 << b for b in PAD_PINS)
        self.dut.uio_in.value = pads | self.op << 2 | self.strobe << 1


class ChipPort:
    """test_mesh_compiled's host port, over the chip's pins."""

    def __init__(self, dut, vector, interface):
        self.dut, self.vector, self.interface = dut, vector, interface
        self.link, self.addr, self.got = Link(dut), None, {}
        self.lock, self.held_queues, self.feeders = Lock(), {}, []
        self.poll_count = 0
        self.mem_trace = None
        self.run_started = cocotb.triggers.Event()
        self.clock_hz = interface.get('clock_hz', 50_000_000)
        self.host_streams = {s['cell']: name for name, s in interface['streams'].items() if s['port'] == 'host'}

    def bus(self, wires):
        self.link.bus = ChipBus(self.dut, wires, self.link)
        return self.link.bus

    def tasks(self):
        tasks = [self._receive()] if self.host_streams else []
        # Internal grant tracing is deliberately RTL-only. Shared RTL/GL tests
        # continue to observe only top-level pins; this optional branch is
        # disabled whenever the gate-level flow is selected.
        if os.environ.get('TRACE_HOST_SERVICE') and os.environ.get('GATES') != 'yes':
            self.mem_trace = _MemoryTrace(self.dut, list(self.host_streams))
            tasks.append(self.mem_trace.run())
        return tasks

    def summary(self):
        if self.mem_trace:
            return f'host polls={self.poll_count}; {self.mem_trace.summary()}'
        return f'host polls={self.poll_count}'

    async def _receive(self):
        """Receive streams outside the word network, over the pins: poll the
        receive registers (CTL 0x22/0x23), read each full one at 0x30 + cell
        (the read empties it); an overrun (0x24/0x25) lost a byte."""
        # Optional phase control for the host-service experiment. This branch
        # is inactive in normal RTL/GL regressions; when selected, wait until
        # the host starts the fabric, then offset the first poll relative to
        # that event. All observations still use the public host link/pins.
        if 'HOST_RX_START_DELAY_CYCLES' in os.environ:
            await self.run_started.wait()
            await ClockCycles(self.dut.clk,
                              int(os.environ['HOST_RX_START_DELAY_CYCLES']))
        for name in self.host_streams.values():
            self.got.setdefault(name, [])
        while True:
            cycle_ns = 1e9 / self.clock_hz
            poll_start = int(get_sim_time(unit='ns') / cycle_ns)
            if os.environ.get('FAST_HOST_RX_POLL'):
                # Read only mask bytes containing a host-serviced cell. The
                # default path retains the original five-register poll for
                # apples-to-apples trace comparisons.
                full_bytes = {}
                for addr in sorted({0x22 + cell // 8 for cell in self.host_streams}):
                    full_bytes[addr] = await self.read(CTL + addr)
                full = sum(value << (8 * (addr - 0x22)) for addr, value in full_bytes.items())
            else:
                full = await self.read(CTL + 0x22) | await self.read(CTL + 0x23) << 8
            delivered = 0
            for cell, name in self.host_streams.items():
                if full >> cell & 1:
                    self.got[name].append(await self.read(CTL + 0x30 + cell))
                    delivered += 1
            if os.environ.get('FAST_HOST_RX_POLL'):
                over_bytes = {}
                for addr in sorted({0x24 + cell // 8 for cell in self.host_streams}):
                    over_bytes[addr] = await self.read(CTL + addr)
                over = sum(value << (8 * (addr - 0x24)) for addr, value in over_bytes.items())
            else:
                over = await self.read(CTL + 0x24) | await self.read(CTL + 0x25) << 8
            self.poll_count += 1
            if os.environ.get('TRACE_HOST_SERVICE'):
                poll_end = int(get_sim_time(unit='ns') / cycle_ns)
                self.dut._log.info(
                    'host-service poll=%d start=%d duration=%d cycles full=0x%04x '
                    'delivered=%d overrun=0x%04x',
                    self.poll_count, poll_start, poll_end - poll_start,
                    full, delivered, over)
            if any(over >> c & 1 for c in self.host_streams):
                trace = f'; {self.mem_trace.summary()}' if self.mem_trace else ''
                raise Failure('a receive register overran: the host read too slowly for the line' + trace)

    async def command(self, op, data=0):
        dut = self.dut
        await FallingEdge(dut.clk)
        dut.ui_in.value = data; self.link.op = op; self.link.strobe = 1; self.link.apply()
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
        await self.at(addr)
        await self.command(2, value & 0xff)
        self.addr = addr + 1

    async def read(self, addr):
        async with self.lock:
            await self.at(addr)
            await self.command(3)
            self.addr = addr + 1
            await ClockCycles(self.dut.clk, READ_WAIT)
            return int(self.dut.uo_out.value)

    async def start(self):
        dut = self.dut
        dut.ena.value = 1; dut.ui_in.value = 0; dut.rst_n.value = 0
        self.link.apply()
        await ClockCycles(dut.clk, 4)
        await FallingEdge(dut.clk); dut.rst_n.value = 1
        await ClockCycles(dut.clk, 2)
        self.addr = None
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
        self.run_started.set()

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
        # The 3x6 host map keeps parameter registers at 0x18-0x1B, so its
        # final eight cell flags are exposed in the extension register 0x29.
        # The 3x5 map has only 60 flags and uses the contiguous 0x10-0x17 bank.
        if index >= 64:
            return await self.read(CTL + 0x29) >> (index - 64) & 1
        return await self.read(CTL + 0x10 + index // 8) >> index % 8 & 1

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


class _MemoryTrace:
    """RTL-only SRAM grant and queue telemetry for host-service experiments."""

    def __init__(self, dut, host_cells):
        # This hierarchy is accessed only by ChipPort.tasks' explicit
        # TRACE_HOST_SERVICE and non-gate-level guard.
        self.clk = dut.clk
        fabric = dut.user_project.fabric
        memory = fabric.memory
        self.banks = [(memory.bank0.req, memory.bank0.ready),
                      (memory.bank1.req, memory.bank1.ready)]
        self.rx_full = fabric.rx_full
        self.rx_over = fabric.rx_over
        self.reader_queued = fabric.rd_queued
        self.reader_outstanding = fabric.rd_outstanding
        self.writer_queued = fabric.wr_queued
        self.rx_counts = {}
        try:
            mesh = fabric.fabric
            for cell in host_cells:
                self.rx_counts[cell] = mesh.cells[cell].shifter.tile.rx_count
        except (AttributeError, IndexError, TypeError):
            # Some simulators omit generated hierarchy from VPI. The public
            # full/overrun vectors and SRAM grants remain available in RTL.
            self.rx_counts = {}
        self.rx_count_highwater = {cell: 0 for cell in self.rx_counts}
        self.cycles = 0
        self.requests = [[0] * 3 for _ in self.banks]
        self.grants = [[0] * 3 for _ in self.banks]
        self.waits = [[0] * 3 for _ in self.banks]
        self.conflict_cycles = [0] * len(self.banks)
        self.rx_full_highwater = 0
        self.rx_over_first = None
        self.reader_queued_highwater = 0
        self.reader_outstanding_highwater = 0
        self.writer_queued_highwater = 0

    async def run(self):
        while True:
            await RisingEdge(self.clk)
            await Timer(1, unit='ps')
            self.cycles += 1
            for bank, (req_sig, ready_sig) in enumerate(self.banks):
                req, ready = int(req_sig.value), int(ready_sig.value)
                self.conflict_cycles[bank] += int(req.bit_count() > 1)
                for client in range(3):
                    self.requests[bank][client] += (req >> client) & 1
                    self.grants[bank][client] += (ready >> client) & 1
                    self.waits[bank][client] += ((req & ~ready) >> client) & 1
            full = int(self.rx_full.value)
            self.rx_full_highwater = max(self.rx_full_highwater, full.bit_count())
            over = int(self.rx_over.value)
            if over and self.rx_over_first is None:
                self.rx_over_first = (self.cycles, over)
            self.reader_queued_highwater = max(self.reader_queued_highwater,
                                               int(self.reader_queued.value))
            self.reader_outstanding_highwater = max(self.reader_outstanding_highwater,
                                                    int(self.reader_outstanding.value))
            self.writer_queued_highwater = max(self.writer_queued_highwater,
                                               int(self.writer_queued.value))
            for cell, signal in self.rx_counts.items():
                self.rx_count_highwater[cell] = max(self.rx_count_highwater[cell],
                                                    int(signal.value))

    def summary(self):
        banks = []
        for i in range(len(self.banks)):
            banks.append(f'bank{i}: req={self.requests[i]}, grants={self.grants[i]}, '
                         f'waits={self.waits[i]}, conflict_cycles={self.conflict_cycles[i]}')
        return ('RTL SRAM trace cycles=%d; %s; rx_full_highwater=%d; '
                'reader_queued_highwater=%d; reader_outstanding_highwater=%d; '
                'writer_queued_highwater=%d; rx_fifo_highwater=%s; first_overrun=%s' %
                (self.cycles, '; '.join(banks), self.rx_full_highwater,
                 self.reader_queued_highwater, self.reader_outstanding_highwater,
                 self.writer_queued_highwater, self.rx_count_highwater,
                 self.rx_over_first))


# Under gate-level simulation (GATES=yes) a subset that still covers every
# path: the host link and configuration (all), SRAM streams both ways
# (uart), the autonomous wire-timed I2C target, the dedicated I3C target test,
# the host-sequenced function (spi, without the host-delay repeat), and the
# host-fed holding and receive registers (uart_pair_tx, uart_pair_rx), and
# three shifters at once (uart_trio: A3H's shifter in cell 0), and three
# UART receivers at once, which A3H's switches cannot route (compiler
# circt/arch_study/README.md).
GL_PROGRAMS = ('i2c_target', 'spi', 'uart', 'usb', 'uart_pair_tx', 'uart_pair_rx', 'uart_trio', 'combo_srx23_srx64_srx37')
# Programs whose source tests run for tens of milliseconds (Ethernet's three
# 16 ms link sessions per call): no host-delay replay at the chip's pins.
# The replay runs at the mesh's pins (test/Makefile.mesh, SIM=verilator).
LONG_PROGRAMS = ('ethernet_tx_coded',)


@cocotb.test()
async def chip_compiled_programs(dut):
    only = os.environ.get('CHIP_PROGRAM')
    # The I3C image has its own pin-level test below so it can be selected by
    # name and reported independently in RTL and gate-level regressions.
    if only == 'i3c_sdr_target':
        return
    gl = os.environ.get('GATES') == 'yes'
    stems = sorted(str(p)[:-len('.plan.json')] for p in COMPILED.glob(f'*.{CONTRACT}.plan.json'))
    names = [only] if only else GL_PROGRAMS if gl else None
    if names:
        stems = [s for s in stems if Path(s).name.split('.')[0] in names]
    stems = [s for s in stems if Path(s).name.split('.')[0] != 'i3c_sdr_target']
    assert stems, f'no compiled programs for {CONTRACT} in {COMPILED}'
    failures = []
    for stem in stems:
        failures += await run_program(dut, stem, ChipPort,
                                      host_delay=not gl and Path(stem).name.split('.')[0] not in LONG_PROGRAMS)
    assert not failures, failures


@cocotb.test()
async def chip_i3c_sdr_target(dut):
    """Run the I3C SDR target image through the chip's bonded pins and host link."""
    only = os.environ.get('CHIP_PROGRAM')
    if only and only != 'i3c_sdr_target':
        return
    stem = COMPILED / f'i3c_sdr_target.{CONTRACT}'
    assert Path(str(stem) + '.plan.json').is_file(), f'missing compiled I3C program {stem}'
    failures = await run_program(
        dut, str(stem), ChipPort,
        host_delay=os.environ.get('GATES') != 'yes',
    )
    assert not failures, failures

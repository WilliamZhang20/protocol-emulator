"""The mesh chip at its pins (FABRIC_REORG.md step 6): every compiled program
(experiments/grid_fabric/reorg/compiled/*.plan.json) loaded and run through
the Tiny Tapeout pins only, so the same test runs on the RTL and on the
gate-level netlist (AGENTS.md).

The host side is runner's runner with a port that speaks the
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
import json
import os
from pathlib import Path

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, Lock, RisingEdge, Timer

from cocotb_tests.invariants import Failure
from cocotb_tests.runner import run_program

ROOT = Path(__file__).resolve().parents[2]
COMPILED = Path(os.environ.get('CHIP_COMPILED', ROOT / 'experiments/grid_fabric/reorg/compiled_sw'))


CONTRACT = os.environ.get('CHIP_CONTRACT', 'mesh_3x5_edgeio_d_sw')
DUAL = CONTRACT == 'mesh_3x5_edgeio_d_grid15_dual'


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
        if name == 'SLOT6_KIND':
            name = 'SHIFTER' if DUAL else 'CRC'
        first = {'SHIFTER': 1, 'CRC': 0}.get(name)
        if first is not None:
            for c in cells.split(','):
                out[int(c)] = first
    if DUAL:
        assert out == {6: 1, 7: 1, 9: 1, 10: 1, 13: 1}, out
        assert 'crc_pe shared_crc(' in src and 'param_cell == 15' in src
        out[15] = 0
        return out
    assert out.get(6) == 0 and 3 <= sum(v == 1 for v in out.values()) <= 4 and \
        len(out) == 1 + sum(v == 1 for v in out.values()), \
        f'unexpected PE-held cells {out}'
    return out


TEMPORAL = CONTRACT == 'mesh_3x4_temporal'
# GRID12 writes programs directly through configuration bytes.
PE_HELD = {} if TEMPORAL else pe_held_cells()
PAIRED_LUTS = TEMPORAL or DUAL and '.PAIRED_LUTS(1)' in (ROOT / 'src/mesh.v').read_text()
LOAD_FORMAT = 'spatial.load.v1'
REGENERATE = ('python3 <compiler>/backend/hardware/load_sequence.py STEM '
              '(STEM.hex + STEM.mesh.json -> STEM.load.json)')


def load_sequence(stem, vector, interface):
    """The program's load sequence (STEM.load.json, written by the compiler:
    backend/hardware/load_sequence.py), checked here against the vector and
    mesh.v's PE-held cells, independently of the compiler: the same
    configuration bytes, the same parameter writes, the documented framing.
    Every host (this test, the FPGA package, the board firmware) replays the
    same file, so a wrong or stale one must fail here, not on a board."""
    expected = "lut36-v1" if os.environ.get("COMPACT_LOGIC") == "1" else None
    if os.environ.get("LUT_CASCADE") == "1":
        expected = "lut30-paired-v2" if PAIRED_LUTS else "lut30-cascade-v1"
    if interface.get("logic_format") != expected:
        raise Failure(f"{stem}: logic format mismatch, expected {expected or 'legacy'}")
    if os.environ.get('MIXED_TIMERS') == '1':
        for cell, capability in {3: 0, 4: 0, 5: 2, 8: 1, 11: 1, 12: 2, 14: 1}.items():
            mode = (vector >> (512 * cell + 400)) & 0xffff
            if mode & 7 == 3 and capability < (2 if mode >> 8 else 1):
                raise Failure(f'{stem}: unsupported resynchronization in timer cell {cell}')
    path = Path(stem + '.load.json')
    if not path.exists():
        raise Failure(f'{path.name} missing: {REGENERATE}')
    seq = json.loads(path.read_text())
    where = f'{path.name} (stale or wrong: {REGENERATE})'
    if seq.get('format') != LOAD_FORMAT:
        raise Failure(f'{where}: format {seq.get("format")!r}, not {LOAD_FORMAT}')
    if TEMPORAL and (seq.get('contract') != CONTRACT or interface.get('contract') != CONTRACT
                     or seq.get('revision') != 3 or interface.get('revision') != 3
                     or seq.get('layout') != 'LTSLSLFTTFLS'
                     or interface.get('layout') != seq['layout']
                     or seq.get('config_bits') != 896*8 or vector.bit_length() > 896*8):
        raise Failure(f'{where}: invalid GRID12 configuration')
    narrow = bool(interface.get('narrow'))
    mode = NARROW if narrow else 0
    if seq['narrow'] != narrow:
        raise Failure(f'{where}: narrow {seq["narrow"]}, mesh.json says {narrow}')
    load = seq['load']
    if (load[0]['op'], load[0]['addr'], load[0]['value']) != ('write', CTL, mode | 0x06):
        raise Failure(f'{where}: does not start by holding and clearing the mesh')
    cfg = [(st['addr'] - CFG, st['value']) for st in load if st['op'] == 'write' and CFG <= st['addr'] < CTL]
    want = [(b, vector >> (8 * b) & 0xff) for b in range((vector.bit_length() + 7) // 8) if vector >> (8 * b) & 0xff]
    if TEMPORAL:
        want = list(enumerate(vector.to_bytes(896, 'little')))
    if cfg != want:
        raise Failure(f'{where}: configuration bytes differ from the vector')
    release = next((i for i, st in enumerate(load) if st['op'] == 'write' and st['addr'] == CTL and i), None)
    if release is None or load[release]['value'] != mode or load[release + 1]['op'] != 'poll':
        raise Failure(f'{where}: no release and loaded poll after the configuration')
    params, writes = [], [st for st in load[release + 2:]]
    if len(writes) % 4 or any(st['op'] != 'write' for st in writes):
        raise Failure(f'{where}: after the poll only parameter writes may follow')
    for i in range(0, len(writes), 4):
        group = writes[i:i + 4]
        if [st['addr'] for st in group] != [CTL + 0x18 + k for k in range(4)]:
            raise Failure(f'{where}: a parameter write is not CTL 0x18-0x1B in order')
        params.append((group[0]['value'], group[1]['value'], group[2]['value'] | group[3]['value'] << 8))
    held = []
    for cell, first in PE_HELD.items():
        base = 6 * 512 + 240 if cell == 15 else cell * 512 + 368
        for w in range(8 if first == 0 else 7 if DUAL else 6):
            value = vector >> (base + 16 * w) & 0xffff
            if value:
                held.append((cell, (first + w) % 7 if first else w, value))
    held.sort()
    if sorted(params) != held:
        raise Failure(f'{where}: parameter writes differ from the PE-held tile words')
    if seq['run'] != [{'op': 'write', 'addr': CTL, 'value': mode | 0x01, 'what': 'run'}]:
        raise Failure(f'{where}: run is not CTRL = run')
    return seq


def port_for(cls, stem, *extra):
    """run_program's port factory: a port that loads through STEM.load.json."""
    def make(dut, vector, interface):
        port = cls(dut, vector, interface, *extra)
        port.load_seq = load_sequence(stem, vector, interface)
        return port
    return make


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
    """runner's host port, over the chip's pins."""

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
        # The compiler's load sequence (load_sequence() checked it against
        # the vector): hold and clear, configuration bytes, release, wait for
        # loaded, the PE-held registers over the parameter port.
        for st in self.load_seq['load']:
            if st['op'] == 'write':
                await self.write(st['addr'], st['value'])
                if st.get('link') == 'nibble':
                    self.link.narrow = True               # this CTRL write set nibble mode
            elif st['op'] == 'poll':
                for _ in range(st['tries']):
                    if await self.read(st['addr']) & st['mask']:
                        break
                else:
                    raise Failure('the mesh did not finish loading its configuration')
            else:
                raise Failure(f'unknown load step {st["op"]!r}')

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
        for st in self.load_seq['run']:
            await self.write(st['addr'], st['value'])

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

    async def open_writer2(self, base, capacity):
        await self._pair(0x48, base)
        await self._pair(0x4A, capacity)
        await self.write(CTL + 0x4C, 0)

    async def send2(self, base, length):
        await self._pair(0x40, base)
        await self._pair(0x42, length)
        await self.write(CTL + 0x44, 0)

    async def reader2_finished(self):
        return not (await self.read(CTL + 0x45) & 0x40)


    async def page_count(self, index):
        address = CTL + 0x50 + 2 * index
        low = await self.read(address)
        return 256 if await self.read(address+1) else low

    async def written2(self):
        while True:
            hi = await self.read(CTL + 0x4E)
            lo = await self.read(CTL + 0x4D)
            if await self.read(CTL + 0x4E) == hi:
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
        """A host-fed stream (runner MeshPort.held) over the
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
GL_PROGRAMS = ('dma2_rx', 'dma2_tx', 'i2c_target', 'spi', 'uart', 'usb', 'uart_pair_tx', 'uart_pair_rx', 'uart_trio', 'combo_srx23_srx64_srx37')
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
        failures += await run_program(dut, stem, port_for(ChipPort, stem),
                                      host_delay=not gl and Path(stem).name.split('.')[0] not in LONG_PROGRAMS)
    assert not failures, failures


# ---- host bit-banging (host_interface command 7 and BB_* registers) ---------
BB_OE, BB_OD, BB_VAL, BB_PINS = 0x28, 0x29, 0x2A, 0x2B
BITBANG_PROGRAMS = ('uart', 'i2c_target')    # host stream traffic; wire-timed


class BitBangPort(ChipPort):
    """ChipPort that also runs a 1-Wire master by host bit-banging on a pad
    the program leaves free, for as long as the program's test runs. The
    pad's timing is the host's: each step is one command-7 strobe on the
    link the program's own host traffic shares (the port's lock), held for
    the timed part of a slot only."""

    def __init__(self, dut, vector, interface, pad, log):
        super().__init__(dut, vector, interface)
        self.pad, self.log, self.device, self.done = pad, log, None, False

    def bus(self, wires):
        from peers.onewire import OneWireDevice
        bus = super().bus(wires)
        self.us = round(1e3 / CLOCK_NS)
        self.device = OneWireDevice(bus, self.dut, 'onewire', self.pad, self.us)
        return bus

    def tasks(self):
        return super().tasks() + self.device.tasks() + [self._master()]

    async def settle(self):
        """Hold the test open until this test's 1-Wire READ ROM finishes
        (at most 5 ms)."""
        for _ in range(5000):
            if self.done:
                return
            await self._wait_us(1)
        self.log['unfinished'] += 1

    async def _bb(self, level):
        """One command 7: pad <- level; returns the pads as sampled."""
        await self._strobe(7, (1 << self.pad) << 4 | level << self.pad)
        return int(self.dut.uo_out.value)

    async def _wait_us(self, t):
        await ClockCycles(self.dut.clk, max(1, round(t * self.us)))

    def _now_us(self):
        return cocotb.utils.get_sim_time('ns') / 1e3

    async def _slot(self, low_us, sample=False):
        async with self.lock:
            t0 = self._now_us()
            await self._bb(0)
            await self._wait_us(low_us)
            await self._bb(1)
            got = None
            if sample:
                got = await self._bb(1) >> self.pad & 1
                if self._now_us() - t0 > 2.0 + STROBE_HIGH * CLOCK_NS / 1e3:
                    self.log['late'] += 1
        # The slot (6-16 us at overdrive) and recovery: a device's 0 holds
        # the line 4 us from the edge.
        await self._wait_us(max(1, 8 - (self._now_us() - t0)))
        return got

    async def _master(self):
        from peers.onewire import crc8
        await self.write(CTL + BB_OD, 1 << self.pad)
        await self.write(CTL + BB_OE, 1 << self.pad)
        while True:
            async with self.lock:
                await self._bb(0)
            await self._wait_us(60)
            async with self.lock:
                await self._bb(1)
                await self._wait_us(7)
                present = not (await self._bb(1) >> self.pad & 1)
            await self._wait_us(30)
            if not present:
                self.log['absent'] += 1
                continue
            for i in range(8):
                await self._slot(0.4 if 0x33 >> i & 1 else 8)
            bits = [await self._slot(0.4, sample=True) for _ in range(64)]
            rom = [sum(bits[8 * b + i] << i for i in range(8)) for b in range(8)]
            if rom == self.device.rom and crc8(rom[:7]) == rom[7]:
                self.log['ok'] += 1
            else:
                self.log['bad'].append(rom)
            self.done = True


CLOCK_NS = 20


@cocotb.test()
async def chip_host_bitbang(dut):
    """Host bit-banging at the pins: the host runs a 1-Wire master (a
    protocol no fabric program maps) on a free pad with command 7 while the
    mesh runs a program on its own pads: uart (host stream traffic on the
    same link) and i2c_target (wire-timed, autonomous). The programs' tests
    must pass unchanged, and each test's 1-Wire READ ROM must return the
    device's ROM with its CRC, with the slot timing the device referees."""
    global CLOCK_NS
    only = os.environ.get('CHIP_PROGRAM')
    failures = []
    gl = os.environ.get('GATES') == 'yes'
    for program in BITBANG_PROGRAMS[:1] if gl else BITBANG_PROGRAMS:     # gate level: uart only
        if only and only != program:
            continue
        stem = str(COMPILED / f'{program}.{CONTRACT}.plan.json')[:-len('.plan.json')]
        plan = json.loads(Path(stem + '.plan.json').read_text())
        CLOCK_NS = 1e9 / plan['clock_hz']
        used = set(plan['pins'].values()) | {p for t in plan['tests'] for w in t['wires'] for p in w}
        pad = min(set(range(len(PAD_PINS))) - used)
        log = {'ok': 0, 'bad': [], 'absent': 0, 'late': 0, 'unfinished': 0}
        ports = []

        def make(dut, vector, interface):
            ports.append(port_for(BitBangPort, stem, pad, log)(dut, vector, interface))
            return ports[-1]
        failures += await run_program(dut, stem, make, host_delay=False)
        problems = [p for port in ports for p in port.device.problems]
        dut._log.info('bit-bang 1-Wire on pad %d beside %s: %d of %d tests read the ROM, problems %s, log %s',
                      pad, program, log['ok'], len(ports), problems[:3], log)
        if problems or log['bad'] or log['absent'] or log['late'] or log['unfinished'] or log['ok'] < len(ports):
            failures.append(f'1-Wire beside {program}: {problems[:3]} {log}')
    assert not failures, failures


@cocotb.test()
async def chip_bitbang_registers(dut):
    """The bit-bang registers at the pins, in nibble mode: a claimed pad is
    the host's (push-pull and open drain, uio pads and a split pad's
    output), PINS and command 7 read the pads, and releasing the claim
    returns the pad to the mesh (held: not driven)."""
    from cocotb.clock import Clock
    clock = cocotb.start_soon(Clock(dut.clk, 20, unit='ns').start())
    port = ChipPort(dut, 0, {'streams': {}})
    bus = port.bus([])
    runner = cocotb.start_soon(bus.run())
    try:
        dut.ena.value = 1; dut.rst_n.value = 0
        port.link.apply()
        await ClockCycles(dut.clk, 4)
        await FallingEdge(dut.clk); dut.rst_n.value = 1
        await ClockCycles(dut.clk, 2)
        await port.write(CTL + 0x00, NARROW | 0x02)
        port.link.narrow = True
        idle = lambda: not any(bus.chip_driven(p) for p in range(4)) and all(bus.level(p) for p in range(8, 12))
        assert idle(), 'a held mesh drives a pad'
        # pad 1 push-pull low, pad 3 open drain released, split pad 5's output high then low
        await port.write(CTL + BB_OD, 0x08)
        await port.write(CTL + BB_VAL, 0xFF)
        await port.write(CTL + BB_OE, 0x2A)
        assert bus.chip_driven(1) and bus.level(1) == 1 and not bus.chip_driven(3) and bus.level(9) == 1
        await port.command(7, 0x0)                          # mask 0: all claimed pads 0-3 to 0
        assert bus.level(1) == 0 and bus.chip_driven(3) and bus.level(3) == 0
        await port.command(6, 0x8); await port.command(7, 0x8)    # mask pad 3 only: release it
        assert bus.level(1) == 0 and not bus.chip_driven(3)
        await port.write(CTL + BB_VAL, 0xD7)                # split pad 5 (uo[5]) low; pad 1 high, pad 3 low
        assert bus.level(9) == 0 and bus.level(1) == 1 and bus.level(3) == 0
        await port.write(CTL + BB_VAL, 0xDF)                # pad 3 released
        bus.drive[(2, 'peer')] = 0; bus.drive[(6, 'peer')] = 0   # a peer pulls pad 2 and split input 6
        await ClockCycles(dut.clk, 4)
        pins = await port.read(CTL + BB_PINS)
        assert pins == 0b10111011, f'PINS read {pins:08b}'
        await port.command(6, 0x2); await port.command(7, 0x0)    # pad 1 low; samples the pads before it
        assert bus.level(1) == 0 and int(dut.uo_out.value) & 0xF == 0b1011, f'{int(dut.uo_out.value):08b}'
        await port.command(6, 0)                            # the high half: pads 4-7
        assert int(dut.uo_out.value) & 0xF == 0b1011
        await port.write(CTL + BB_OE, 0)                    # back to the mesh
        bus.drive.clear()
        assert idle(), 'a released pad stays driven'
        assert await port.read(CTL + BB_OE) == 0 and await port.read(CTL + BB_OD) == 0x08
    finally:
        runner.cancel(); clock.cancel()


@cocotb.test()
async def chip_eight_outputs(dut):
    """Exercise all eight pads at the maximum driver count of each fabric."""
    from cocotb.clock import Clock
    clock = cocotb.start_soon(Clock(dut.clk, 20, unit='ns').start())
    port = ChipPort(dut, 0, {'streams': {}})
    bus = port.bus([])
    task = cocotb.start_soon(bus.run())
    try:
        dut.ena.value = 1
        dut.rst_n.value = 0
        port.link.apply()
        await ClockCycles(dut.clk, 4)
        await FallingEdge(dut.clk)
        dut.rst_n.value = 1
        await ClockCycles(dut.clk, 2)
        # Legacy edge I/O has six drivers. Keep all four bidirectional pads
        # driven and rotate the last pair across the four split outputs.
        groups = [tuple(range(8))] if DUAL or TEMPORAL else [
            (0, 1, 2, 3, 4, 5), (0, 1, 2, 3, 6, 7)]
        patterns = (0, 255, 0x55, 0xaa, *(1 << i for i in range(8)))
        for pads, pattern in ((pads, value) for pads in groups for value in patterns):
            await port.write(CTL, NARROW | 6)
            port.link.narrow = True
            if TEMPORAL:
                for offset in range(856):
                    await port.write(CFG + offset, 0)
            for unit in range(4 if TEMPORAL else 3):
                cfg = 0
                for j in range(2):
                    pad = pads[2*unit + j]
                    cfg |= (17 | (pad << 1)) << (40 + 6*j)
                    cfg |= (64 | ((pattern >> pad) & 1)) << (52 + 12*j)
                for offset in range(0 if TEMPORAL else 5, 10):
                    await port.write(CFG + (856 if TEMPORAL else 996) + unit*10 + offset, (cfg >> (offset*8)) & 255)
            for lane in range(2 if DUAL else 0):
                await port.write(CFG + 330 + 2*lane, 128 | ((pattern >> (6+lane)) & 1))
                await port.write(CFG + 331 + 2*lane, 1)
            await port.write(CTL, NARROW | 1)
            await ClockCycles(dut.clk, 15)
            assert await port.read(CTL) & 9 == 9
            assert int(dut.uio_oe.value) == 0xe1
            actual = sum(bus.level(pin) << i for i, pin in enumerate((0, 1, 2, 3, 8, 9, 10, 11)))
            driven = sum(1 << pad for pad in pads)
            expected = pattern | (0xff ^ driven)  # released split outputs idle high
            assert actual == expected, (actual, expected, pads)
        await port.write(CTL, NARROW | 2)
        assert int(dut.uio_oe.value) == 0
        assert int(dut.uo_out.value) >> 4 == 15
    finally:
        task.cancel()
        clock.cancel()


@cocotb.test(skip=not TEMPORAL)
async def chip_configuration_interlock(dut):
    """Reprogram without power cycling and exercise invalid prefixes at the pins."""
    from cocotb.clock import Clock
    clock = cocotb.start_soon(Clock(dut.clk, 20, unit='ns').start())
    port = ChipPort(dut, 0, {'streams': {}})

    async def reset():
        dut.ena.value = 1
        dut.rst_n.value = 0
        port.addr = None
        port.link.apply()
        await ClockCycles(dut.clk, 4)
        await FallingEdge(dut.clk)
        dut.rst_n.value = 1
        await ClockCycles(dut.clk, 2)

    async def release(valid, oe=0):
        await port.write(CTL, 1)
        status = await port.read(CTL + 1)
        assert bool(status & 128) == valid
        assert int(dut.uio_oe.value) == oe

    async def load(length, drive=False):
        await port.write(CTL, 6)
        for offset in range(length):
            # First pad enabled, output selected from constant high.
            data = {861: 17, 862: 0x10, 863: 4}.get(offset, 0) if drive else 0
            await port.write(CFG + offset, data)

    try:
        await reset()
        await release(False)
        await load(896, True)
        await release(True, 1)
        await load(895, True)
        await release(False)
        await load(1)
        await port.write(CFG + 895, 0)
        await release(False)
        await load(5)
        await reset()
        await port.write(CFG + 895, 0)
        await release(False)
        await load(897)
        await release(False)
        await load(896)
        await release(True)
    finally:
        clock.cancel()

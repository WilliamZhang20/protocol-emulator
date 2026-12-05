#!/usr/bin/env python3
"""Protocol workload as reaction loops with deadlines (goal 2).

A protocol function is supported by the system (host + chip) at a rate when
every loop whose deadline is shorter than the host's reaction time L closes
on the chip, and the wires those loops touch fit the chip's pads. Loops with
deadline >= L, and wires no tight loop touches, can stay with the host.

Deadlines are from the protocol specs, rounded (seconds). Loop kinds:
  response   an external event, then a pin action by the deadline
  sample     read a pin within a window around a timing point
  edge       place an edge with this precision (self-timed output)
A loop with `pausable` belongs to a role that owns the clock or the flow:
the host may run it slower than the named rate (the rate is then not met,
but the function is). The chip's limits (CLOCK, 50 MHz):
  response   >= RESPONSE_CLK clocks: pin synchroniser 2, event register 1,
             fabric 1-2, pad 1
  sample     bit >= SAMPLE_CLK clocks (the serial family passes 4)
  edge       resolution 1 clock

Usage: deadlines.py [--md]   (markdown report on stdout)
"""
import sys

CLOCK = 50e6
RESPONSE_CLK = 6
SAMPLE_CLK = 4
PADS_BIDIR = 4                 # uio 0, 5, 6, 7
R1_IN, R1_OUT = 4, 4           # narrow host link: ui[7:4] in, uo[7:4] out

# Host reaction time through the chip's link: poll a flag (address low,
# address high, read) then act (one host event or a write).
HOSTS = {
    'link-speed': 0.6e-6,      # FPGA / PIO at the link's limit (~6 clk/command), estimate
    'MCU C': 2e-6,             # RP2040-class C toggling the link, estimate
    'MicroPython': 200e-6,     # estimate
}

us, ns, ms = 1e-6, 1e-9, 1e-3

# Demonstrated on candidate 4 (mesh_3x5_sh4tc5_win): compiled, pin-tested and
# per-program STA positive (2026-12-05 sweep). rate = demonstrated rate.
# (programs, rate label, rate tested, the fabric's bound on the rate)
DEMO = {
    'uart': ('uart, uart_trio, uart_pair_*', '4 clk/bit in the serial family', 12.5e6, 12.5e6),
    'spi_ctl': ('spi, spi_family', 'half >= 4 clk (mode 0; mode 3: 6)', 6.25e6, 6.25e6),
    'spi_tgt': ('spi_target', '2.5 MHz SCK', 2.5e6, 4e6),
    'i2c_ctl': ('i2c_uart_tx', '100 kHz', 100e3, 1e6),
    'i2c_tgt': ('i2c_target, i2c_target_rw', '625 kHz SCL', 625e3, 1e6),
    'ps2_host': ('ps2_host', '12.5-16.7 kHz', 16.7e3, 1e6),
    'ps2_dev': ('ps2', '~12 kHz', 16.7e3, 1e6),
    'jtag': ('jtag', '1.56 MHz TCK', 1.56e6, 6.25e6),
    'swd': ('swd', '1.56 MHz SWCLK', 1.56e6, 6.25e6),
    'usb_ls': ('usb_device, usb_device_in, usb_device_rx', '1.5 Mb/s', 1.5e6, 1.5e6),
    'eth10': ('ethernet_rx, ethernet_tx_coded', '10 Mb/s at a 40 MHz chip clock', 10e6, 10e6),
    'i3c_tgt': ('i3c_sdr_target (ENTDAA stops after 5 of 8 bytes)', '625 kHz SCL', 625e3, 4e6),
}


def L(name, kind, deadline, wires, pausable=False):
    return dict(name=name, kind=kind, d=deadline, wires=wires, pausable=pausable)


def rates(*pairs):
    return list(pairs)


# function: role, wires {name: 'bidir'|'in'|'out'}, rates [(label, params)],
# loops(params) -> [loop], status: ('demo', key) | ('equiv', key, why) | ('untested', why)
FUNCTIONS = []


def fn(name, wires, rate_list, loops, status, note='', max_rate=None):
    if max_rate is None and status[0] in ('demo', 'equiv'):
        max_rate = DEMO[status[1]][3]
    FUNCTIONS.append(dict(name=name, wires=wires, rates=rate_list, loops=loops, status=status, note=note,
                          max_rate=max_rate))


def bit(r):
    return 1 / r


# ---- asynchronous serial ----------------------------------------------------
UART_RATES = rates(('9.6 kBd', 9600), ('115 kBd', 115200), ('1 MBd', 1e6), ('3 MBd', 3e6))
fn('UART RX', {'rx': 'in'}, UART_RATES,
   lambda r: [L('sample each bit (mid-bit, from the start edge)', 'sample', 0.3 * bit(r), ['rx'])],
   ('demo', 'uart'))
fn('UART TX', {'tx': 'out'}, UART_RATES,
   lambda r: [L('place each edge (frame error budget)', 'edge', 0.05 * bit(r), ['tx'])],
   ('demo', 'uart'), 'pausable between frames only')
fn('MIDI in/out', {'rx': 'in', 'tx': 'out'}, rates(('31.25 kBd', 31250)),
   lambda r: [L('sample', 'sample', 0.3 * bit(r), ['rx']), L('edge', 'edge', 0.05 * bit(r), ['tx'])],
   ('equiv', 'uart', 'UART at 31.25 kBd'))
fn('DMX512 TX', {'tx': 'out'}, rates(('250 kBd', 250e3)),
   lambda r: [L('edge', 'edge', 0.05 * bit(r), ['tx']), L('break >= 88 us, MAB >= 8 us', 'edge', 2 * us, ['tx'])],
   ('equiv', 'uart', 'UART + a timed break'))
fn('Modbus RTU frame end', {'rx': 'in'}, rates(('19.2 kBd', 19200)),
   lambda r: [L('sample', 'sample', 0.3 * bit(r), ['rx']),
              L('frame end: 1.5 character silence', 'response', 1.5 * 11 * bit(r), ['rx'])],
   ('equiv', 'uart', 'UART; silence timeout on a timer or the host'))
fn('LIN responder', {'lin': 'bidir'}, rates(('19.2 kb/s', 19200)),
   lambda r: [L('sample', 'sample', 0.3 * bit(r), ['lin']),
              L('break (>= 13 bits low) then sync', 'sample', 0.3 * bit(r), ['lin']),
              L('response within the frame slot (1.4x nominal)', 'response', 10 * bit(r), ['lin'])],
   ('equiv', 'uart', 'UART + break detect; crystal clock, so no sync-field baud trim'))

# ---- clocked serial, chip owns the clock ------------------------------------
SPI_RATES = rates(('1 MHz', 1e6), ('4 MHz', 4e6), ('6.25 MHz', 6.25e6), ('10 MHz', 10e6), ('25 MHz', 25e6))
fn('SPI controller', {'sck': 'out', 'mosi': 'out', 'miso': 'in'}, SPI_RATES,
   lambda r: [L('drive SCK/MOSI, sample MISO', 'edge', 0.5 / r, ['sck', 'mosi', 'miso'], pausable=True)],
   ('demo', 'spi_ctl'), 'CS is slow: host GPIO')
fn('JTAG controller', {'tck': 'out', 'tms': 'out', 'tdi': 'out', 'tdo': 'in'}, rates(('1 MHz', 1e6), ('6.25 MHz', 6.25e6), ('10 MHz', 10e6)),
   lambda r: [L('TCK half period', 'edge', 0.5 / r, ['tck', 'tms', 'tdi', 'tdo'], pausable=True)],
   ('demo', 'jtag'))
fn('SWD controller', {'swclk': 'out', 'swdio': 'bidir'}, rates(('1 MHz', 1e6), ('6.25 MHz', 6.25e6), ('10 MHz', 10e6)),
   lambda r: [L('SWCLK half period, turnaround', 'edge', 0.5 / r, ['swclk', 'swdio'], pausable=True)],
   ('demo', 'swd'))
fn('MDIO controller', {'mdc': 'out', 'mdio': 'bidir'}, rates(('2.5 MHz', 2.5e6),),
   lambda r: [L('MDC half period, turnaround', 'edge', 0.5 / r, ['mdc', 'mdio'], pausable=True)],
   ('equiv', 'swd', 'SWD-like: clock out, bidirectional data with turnaround'), max_rate=6.25e6)
fn('SD host, 1-bit', {'clk': 'out', 'cmd': 'bidir', 'dat0': 'bidir'}, rates(('400 kHz init', 400e3), ('6.25 MHz', 6.25e6), ('25 MHz', 25e6)),
   lambda r: [L('CLK half period (clock may stop)', 'edge', 0.5 / r, ['clk', 'cmd', 'dat0'], pausable=True)],
   ('untested', 'CRC7/CRC16 can be on the host (not time-critical when the clock may stop)'), max_rate=6.25e6)
fn('SD host, 4-bit', {'clk': 'out', 'cmd': 'bidir', 'dat0': 'bidir', 'dat1': 'bidir', 'dat2': 'bidir', 'dat3': 'bidir'},
   rates(('6.25 MHz', 6.25e6), ('25 MHz', 25e6)),
   lambda r: [L('CLK half period', 'edge', 0.5 / r, ['clk', 'cmd', 'dat0', 'dat1', 'dat2', 'dat3'], pausable=True)],
   ('untested', 'four DAT shifters; 3 of 4 captured on the window RTL'), max_rate=6.25e6)
fn('SD host, 4-bit read only', {'clk': 'out', 'cmd': 'bidir', 'dat0': 'in', 'dat1': 'in', 'dat2': 'in', 'dat3': 'in'},
   rates(('6.25 MHz', 6.25e6), ('25 MHz', 25e6)),
   lambda r: [L('CLK half period', 'edge', 0.5 / r, ['clk', 'cmd', 'dat0', 'dat1', 'dat2', 'dat3'], pausable=True)],
   ('untested', 'four DAT shifters'), max_rate=6.25e6)
fn('QSPI flash controller', {'sck': 'out', 'io0': 'bidir', 'io1': 'bidir', 'io2': 'bidir', 'io3': 'bidir'},
   rates(('6.25 MHz', 6.25e6), ('25 MHz', 25e6)),
   lambda r: [L('SCK half period', 'edge', 0.5 / r, ['sck', 'io0', 'io1', 'io2', 'io3'], pausable=True)],
   ('untested', 'four shifters on one clock'), 'CS on host GPIO', max_rate=6.25e6)
fn('I2C controller', {'scl': 'bidir', 'sda': 'bidir'}, rates(('100 kHz', 100e3), ('400 kHz', 400e3), ('1 MHz', 1e6)),
   lambda r: [L('own SCL timing (tHIGH)', 'edge', {100e3: 4.0 * us, 400e3: 0.6 * us, 1e6: 0.26 * us}[r], ['scl', 'sda'], pausable=True),
              L('see a target stretch SCL', 'response', {100e3: 4.0 * us, 400e3: 0.6 * us, 1e6: 0.26 * us}[r], ['scl'], pausable=True)],
   ('demo', 'i2c_ctl'))
fn('SMBus controller', {'scl': 'bidir', 'sda': 'bidir'}, rates(('100 kHz', 100e3),),
   lambda r: [L('own SCL timing', 'edge', 4.0 * us, ['scl', 'sda'], pausable=True),
              L('tHIGH max 50 us: no pause with SCL high', 'response', 50 * us, ['scl'])],
   ('equiv', 'i2c_ctl', 'I2C controller; pauses only with SCL low'))
fn('1-Wire controller', {'dq': 'bidir'}, rates(('standard', 1), ('overdrive', 2)),
   lambda r: [L('read slot: sample before 15 us (2 us OD)', 'sample', 4 * us if r == 1 else 0.5 * us, ['dq'], pausable=True),
              L('write-1 low 1-15 us', 'edge', 4 * us if r == 1 else 0.5 * us, ['dq'], pausable=True)],
   ('untested', 'timer + pad + sample: the UART primitives'))
fn('I2S controller TX', {'bclk': 'out', 'lrck': 'out', 'sd': 'out'}, rates(('48 kHz x 32', 1.536e6),),
   lambda r: [L('BCLK half period, continuous (no pause)', 'edge', 0.5 / r, ['bclk', 'lrck', 'sd'])],
   ('equiv', 'spi_ctl', 'SPI-like controller on a continuous stream'), max_rate=6.25e6)
fn('WS2812 TX', {'dout': 'out'}, rates(('800 kHz', 800e3),),
   lambda r: [L('T0H/T1H +-150 ns, no gap > ~5 us in a frame', 'edge', 150 * ns, ['dout'])],
   ('untested', 'pulse-width code per bit: shifter bit selects a timer width'))
fn('IR NEC TX (38 kHz carrier)', {'ir': 'out'}, rates(('38 kHz', 38e3),),
   lambda r: [L('carrier edges', 'edge', 0.05 / r, ['ir'])],
   ('untested', 'timer carrier gated by a second timer'))
fn('PS/2 device (keyboard)', {'clk': 'bidir', 'data': 'bidir'}, rates(('10-16.7 kHz', 12.5e3),),
   lambda r: [L('own clock, >= 10 kHz (no slower)', 'edge', 0.5 / r, ['clk', 'data']),
              L('host inhibit: abort within a clock', 'response', 0.5 / r, ['clk'])],
   ('demo', 'ps2_dev'))

# ---- the other side owns the clock --------------------------------------------
fn('SPI target', {'cs': 'in', 'sck': 'in', 'mosi': 'in', 'miso': 'out'}, SPI_RATES,
   lambda r: [L('SCK edge -> MISO valid by the next edge', 'response', 0.5 / r, ['sck', 'miso']),
              L('CS fall -> first bit', 'response', 0.5 / r, ['cs', 'miso'])],
   ('demo', 'spi_tgt'))
fn('I2C target', {'scl': 'bidir', 'sda': 'bidir'}, rates(('100 kHz', 100e3), ('400 kHz', 400e3), ('1 MHz', 1e6)),
   lambda r: [L('SCL fall -> SDA valid (tVD;DAT), ACK decision', 'response', {100e3: 3.45 * us, 400e3: 0.9 * us, 1e6: 0.45 * us}[r], ['scl', 'sda']),
              L('START: SDA fall with SCL high', 'sample', {100e3: 4.0 * us, 400e3: 0.6 * us, 1e6: 0.26 * us}[r], ['scl', 'sda'])],
   ('demo', 'i2c_tgt'))
fn('I2C target, stretching', {'scl': 'bidir', 'sda': 'bidir'}, rates(('100 kHz', 100e3), ('400 kHz', 400e3), ('1 MHz', 1e6)),
   lambda r: [L('reflex: SCL fall -> hold SCL low (tLOW)', 'response', {100e3: 4.7 * us, 400e3: 1.3 * us, 1e6: 0.5 * us}[r], ['scl'])],
   ('untested', 'the one tight loop is a reflex; every decision then waits for the host'),
   'needs a controller that honours stretching')
fn('PS/2 host (reads a keyboard)', {'clk': 'bidir', 'data': 'bidir'}, rates(('10-16.7 kHz', 16.7e3),),
   lambda r: [L('sample DATA on CLK fall', 'sample', 0.25 / r, ['clk', 'data']),
              L('send: change DATA while CLK low', 'response', 0.25 / r, ['clk', 'data'])],
   ('demo', 'ps2_host'))
fn('JTAG target (TAP)', {'tck': 'in', 'tms': 'in', 'tdi': 'in', 'tdo': 'out'}, rates(('1 MHz', 1e6), ('10 MHz', 10e6)),
   lambda r: [L('TCK fall -> TDO valid', 'response', 0.5 / r, ['tck', 'tdo'])],
   ('equiv', 'spi_tgt', 'SPI-target-like, TMS state machine in a logic cell'))
fn('1-Wire target', {'dq': 'bidir'}, rates(('standard', 1), ('overdrive', 2)),
   lambda r: [L('master fall -> hold DQ low for a 0 (before tRL ends)', 'response', 1 * us if r == 1 else 0.25 * us, ['dq'])],
   ('untested', 'io fall event -> pad enable for a timed width'))
fn('USB low-speed device', {'dp': 'bidir', 'dm': 'bidir'}, rates(('1.5 Mb/s', 1.5e6),),
   lambda r: [L('sample (NRZI, stuffing)', 'sample', 0.25 / r, ['dp', 'dm']),
              L('EOP -> handshake/data within 7.5 bits', 'response', 7.5 / r, ['dp', 'dm'])],
   ('demo', 'usb_ls'), 'the answer (ACK/NAK/data) is prepared by the host ahead; NAK is always legal')
fn('USB full-speed device', {'dp': 'bidir', 'dm': 'bidir'}, rates(('12 Mb/s', 12e6),),
   lambda r: [L('sample', 'sample', 0.25 / r, ['dp', 'dm']),
              L('EOP -> response within 7.5 bits', 'response', 7.5 / r, ['dp', 'dm'])],
   ('untested', 'needs 4 clk/bit: exactly a 48 MHz chip clock'))
fn('10BASE-T (Manchester)', {'td': 'out', 'rd': 'in'}, rates(('10 Mb/s', 10e6),),
   lambda r: [L('half-bit edges and samples', 'sample', 0.5 / r, ['td', 'rd'])],
   ('demo', 'eth10'), 'chip clock 40 MHz (2 clk per half bit)')
fn('CAN node', {'tx': 'out', 'rx': 'in'}, rates(('125 kb/s', 125e3), ('500 kb/s', 500e3), ('1 Mb/s', 1e6)),
   lambda r: [L('sample point with resync on edges', 'sample', 0.15 / r, ['rx']),
              L('arbitration: lost -> recessive by the next bit', 'response', 0.3 / r, ['tx', 'rx']),
              L('CRC -> ACK slot, stuff error -> error flag', 'response', 1 / r, ['tx', 'rx'])],
   ('untested', 'CRC15 on the CRC PE + stuffing; can_window was on the window RTL'))
fn('HDMI-CEC follower', {'cec': 'bidir'}, rates(('~400 b/s', 417),),
   lambda r: [L('ACK: hold low before the initiator releases (0.6 ms)', 'response', 0.4 * ms, ['cec']),
              L('arbitration sample at 1.05 ms', 'sample', 0.2 * ms, ['cec'])],
   ('untested', 'a slow timer + pad; cec_header_tx was on the window RTL'))
fn('IR NEC RX (demodulated)', {'ir': 'in'}, rates(('562 us unit', 1 / 562e-6),),
   lambda r: [L('measure marks/spaces', 'sample', 100 * us, ['ir'])],
   ('untested', 'timer capture'))
fn('SENT RX', {'sent': 'in'}, rates(('3 us tick', 1 / 3e-6),),
   lambda r: [L('measure fall-to-fall in ticks (+-0.5 tick)', 'sample', 1.5 * us, ['sent'])],
   ('untested', 'timer capture of intervals into a shifter/register'))
fn('I3C SDR target', {'scl': 'in', 'sda': 'bidir'}, rates(('1 MHz', 1e6), ('12.5 MHz', 12.5e6)),
   lambda r: [L('SCL fall -> SDA (push-pull tSCO, half period)', 'response', 0.5 / r, ['scl', 'sda']),
              L('DAA: arbitrate each ID bit, drop out on loss', 'response', 0.5 / r, ['scl', 'sda'])],
   ('demo', 'i3c_tgt'))


# Reactive cores: what a response loop needs from the fabric, by loop name.
CORES = [
    ('silence', 'timeout on a quiet line', 'demo', 'ethernet_rx gap timer'),
    ('frame slot', 'prepared reply after a header', 'equiv', 'usb_device'),
    ('see a target stretch', 'wait on a level', 'demo', 'i2c controller vs stretching peer'),
    ('tHIGH max', 'self-timed (no wait with SCL high)', 'demo', 'i2c_uart_tx'),
    ('host inhibit', 'abort on a level', 'demo', 'ps2'),
    ('ACK decision', 'decide on a received byte (address match)', 'demo', 'i2c_target_rw'),
    ('MISO valid', 'shift out on an external clock', 'demo', 'spi_target'),
    ('CS fall', 'shift out on an external clock', 'demo', 'spi_target'),
    ('TDO valid', 'shift out on an external clock', 'demo', 'spi_target'),
    ('change DATA while CLK low', 'shift out on an external clock', 'demo', 'ps2_host'),
    ('push-pull tSCO', 'shift out on an external clock', 'demo', 'i3c_sdr_target'),
    ('reflex', 'reflex: hold a line on an edge until released', 'untested', 'io event -> logic latch -> pad; host flag releases'),
    ('hold DQ low', 'reflex: hold a line on an edge for a timed width (bit-dependent)', 'untested', 'io event -> timer -> pad, gated by the next shifter bit'),
    ('ACK: hold low', 'reflex: hold a line on an edge for a timed width (bit-dependent)', 'untested', 'as 1-Wire target'),
    ('EOP', 'prepared reply after packet end', 'demo', 'usb_device'),
    ('arbitration', 'arbitration: compare own bit with the bus, drop out', 'failing', 'I3C ENTDAA stops after 5 of 8 bytes'),
    ('DAA', 'arbitration: compare own bit with the bus, drop out', 'failing', 'I3C ENTDAA stops after 5 of 8 bytes'),
    ('stuff error', 'check on the fly, answer in the next bit', 'equiv', 'check_crc (coded frames), crc_link_trace'),
]


def core_of(loop):
    for key, core, st, ev in CORES:
        if key in loop['name']:
            return core, st, ev
    raise KeyError(loop['name'])


def chip_ok(loop):
    d = loop['d']
    if loop['kind'] == 'response':
        return d >= RESPONSE_CLK / CLOCK
    if loop['kind'] == 'sample':
        return d >= SAMPLE_CLK / CLOCK / 4      # window ~ a quarter bit at 4 clk/bit
    return d >= 1 / CLOCK


def pads_needed(wires, fast):
    bidir = sum(1 for w in fast if wires[w] == 'bidir')
    ins = sum(1 for w in fast if wires[w] == 'in')
    outs = sum(1 for w in fast if wires[w] == 'out')
    return bidir, ins, outs


DRIVEN_MAX = 4                 # two io cells x pad A/B: the fabric drives at most 4 pads


def fits(b, i, o, r1):
    if b + o > DRIVEN_MAX:
        return False
    if not r1:
        return b + i + o <= PADS_BIDIR
    # R1's extra outputs add no drivers; its extra inputs take inputs first
    return b + o + max(0, i - R1_IN) <= PADS_BIDIR


def classify(f, r, host_L):
    loops = f['loops'](r)
    tight = [lp for lp in loops if lp['d'] < host_L]
    if not tight:
        return 'HOST', tight, None
    if not all(chip_ok(lp) for lp in tight) or (f['max_rate'] and r > f['max_rate'] * 1.001):
        return 'CLOCK', tight, None
    fast = sorted({w for lp in tight for w in lp['wires']})
    b, i, o = pads_needed(f['wires'], fast)
    if not fits(b, i, o, r1=False):
        return ('R1' if fits(b, i, o, r1=True) else 'PINS'), tight, (b, i, o)
    st = f['status']
    if st[0] == 'demo' and r <= DEMO[st[1]][2] * 1.001:
        return 'CHIP', tight, (b, i, o)
    return ('CHIP?' if st[0] == 'untested' else 'CHIP~'), tight, (b, i, o)


LEGEND = {
    'HOST': 'host alone (every deadline >= L): bit-banged through the chip or on host GPIO',
    'CHIP': 'tight loops on the chip, demonstrated on candidate 4',
    'CHIP~': 'tight loops on the chip: same primitives as a demonstrated program, or a demonstrated program at a higher rate than tested (within the fabric bound)',
    'CHIP?': 'tight loops on the chip, not yet demonstrated (a program to write)',
    'R1': 'fits only with the narrow-host-link pins (R1)',
    'PINS': 'needs more fast pins than even R1 gives',
    'CLOCK': 'a deadline below the chip\'s clock limits (50 MHz)',
}


def fmt_t(t):
    if t >= 1e-3:
        return f'{t / 1e-3:.3g} ms'
    if t >= 1e-6:
        return f'{t / 1e-6:.3g} us'
    return f'{t / 1e-9:.3g} ns'


def report():
    out = []
    p = out.append
    hosts = list(HOSTS)
    p('| function | rate | tightest loop | ' + ' | '.join(f'{h} (L={fmt_t(HOSTS[h])})' for h in hosts) + ' | chip evidence |')
    p('|---|---|---|' + '---|' * len(hosts) + '---|')
    counts = {h: {} for h in hosts}
    for f in FUNCTIONS:
        for label, r in f['rates']:
            loops = f['loops'](r)
            tl = min(loops, key=lambda lp: lp['d'])
            cells = []
            for h in hosts:
                c, tight, pads = classify(f, r, HOSTS[h])
                counts[h][c] = counts[h].get(c, 0) + 1
                extra = f' ({pads[0]}b/{pads[1]}i/{pads[2]}o)' if c in ('R1', 'PINS') else ''
                if c != 'HOST' and all(lp['pausable'] for lp in tight):
                    extra += ' *'
                cells.append(c + extra)
            st = f['status']
            ev = (f'{DEMO[st[1]][0]} @ {DEMO[st[1]][1]}' if st[0] == 'demo' else
                  f'like {DEMO[st[1]][0]}: {st[2]}' if st[0] == 'equiv' else st[1])
            pz = ' (pausable)' if tl['pausable'] else ''
            p(f"| {f['name']} | {label} | {tl['name']}: {fmt_t(tl['d'])}{pz} | " + ' | '.join(cells) + f' | {ev} |')
    p('')
    p('| class | ' + ' | '.join(hosts) + ' |')
    p('|---|' + '---|' * len(hosts))
    for c in LEGEND:
        p(f'| {c} | ' + ' | '.join(str(counts[h].get(c, 0)) for h in hosts) + ' |')
    p('')
    for c, s in LEGEND.items():
        p(f'- **{c}**: {s}')
    p('- `*`: every tight loop is pausable (the chip owns the clock): the host alone runs the function at a lower rate')
    return '\n'.join(out)


def reduction(host='MCU C'):
    """Split every chip-needing function's tight loops into generic capture /
    playback (non-reactive: bandwidth only) and reactive cores."""
    out = []
    p = out.append
    cores = {}
    generic = []
    for f in FUNCTIONS:
        for label, r in f['rates']:
            c, tight, _ = classify(f, r, HOSTS[host])
            if c in ('HOST', 'CLOCK'):
                continue
            react = [lp for lp in tight if lp['kind'] == 'response']
            other = [lp for lp in tight if lp['kind'] != 'response']
            if not react:
                rate = min(1 / min(lp['d'] for lp in other), CLOCK)
                generic.append((f['name'], label, rate))
            for lp in react:
                core, st, ev = core_of(lp)
                cores.setdefault((core, st, ev), []).append(f"{f['name']} @ {label}")
    p(f'### Reduction at L = {fmt_t(HOSTS[host])} ({host})')
    p('')
    p(f'{len(generic)} function-rates need the chip only for non-reactive timing: generic timed '
      'playback (host-prepared levels) and oversampled capture, bounded by stream bandwidth:')
    p('')
    p('| function | rate | samples/s needed |')
    p('|---|---|---|')
    for n, label, rate in generic:
        p(f'| {n} | {label} | {rate / 1e6:.3g} M |')
    p('')
    p('Reactive cores (a pin event, then a pin action, faster than the host):')
    p('')
    p('| core | status on candidate 4 | evidence / plan | function-rates |')
    p('|---|---|---|---|')
    for (core, st, ev), users in sorted(cores.items(), key=lambda kv: -len(kv[1])):
        p(f'| {core} | {st} | {ev} | {len(users)}: {", ".join(sorted(set(users)))} |')
    return '\n'.join(out)


if __name__ == '__main__':
    print(report())
    print()
    print(reduction())

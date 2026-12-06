<!---

This file is used to generate your project datasheet. Please fill in the information below and delete any unused
sections.

You can also include images in this folder and reference them in the markdown. Each image must be less than
512 kb in size, and the combined size of all images must be less than 1 MB.
-->

## How it works

The chip speaks serial protocols on its pins (UART, SPI, I2C, PS/2,
low-speed USB, 10BASE-T Ethernet, JTAG, SWD and others), but none of them
is built into the hardware. It is a small reconfigurable fabric of 15
processing elements (PEs) in a 3 x 5 grid:

| | col 0 | col 1 | col 2 | col 3 | col 4 |
|---|---|---|---|---|---|
| row 0 | shifter | logic | io | logic | timer |
| row 1 | shifter | CRC | shifter | timer | io |
| row 2 | timer | timer | logic | timer | timer |

- **io**: watches the pins (levels and edges) and drives the pads.
- **timer**: bit timing, timeouts and counting (also a counter).
- **shifter**: frames, sends and receives words, with bit stuffing, NRZI,
  Manchester and parity.
- **CRC**: any CRC up to 32 bits, linked to the shifter beside it.
- **logic**: eight 4-input LUTs with registers, or a small state machine.

PEs are wired together through eight overlapping 2 x 2 switch windows. A
16-bit word network connects the shifters to two 1 KB SRAM banks through
stream engines, with optional escape, compare, gate, split and interleave
stages on the way.

A program (written in the protocol-emulator-compiler's language) is a
configuration of these PEs and wires. The host loads it, releases the
fabric, and the fabric then runs the protocol every clock cycle on its
own, so bit timing is exact.

## How to test

The host (for example the RP2040 on the demo board) talks to the chip
over `ui_in[7:0]` (data), `uio[1]` (strobe: one command per rising edge)
and `uio[4:2]` (command). Read data appears on `uo_out[7:0]`.

| Command | Action |
|---|---|
| 0 | address[7:0] = data |
| 1 | address[15:8] = data |
| 2 | write data at address, then address + 1 |
| 3 | read address onto `uo_out`, then address + 1 |
| 4 | host events: data[3:0] for one clock |
| 5 | clear the sticky flags |
| 6 | nibble mode: data[3:0] is the next command's high nibble; `uo_out[3:0]` shows read data[7:4] |
| 7 | bit-bang: claimed pads 0-3 under mask data[7:4] (0: all) take data[3:0]; read data = the eight pads, sampled |

Address map: `0x0000-0x07FF` SRAM (bit 10 selects the bank),
`0x1000-0x13E3` configuration bytes (written while the fabric is held),
`0x2000-` control registers (run/hold, stream start, packet queue, PE
parameters, flags, bit-bang). `src/host_interface.v` lists every
register.

Nibble mode (CTRL[3]) moves the host link to `ui_in[3:0]` and
`uo_out[3:0]`, and the freed pins become pads 4-7: pad k reads `ui_in[k]`
and drives `uo_out[k]`.

Host bit-banging covers protocols no fabric program maps, beside a
running program: the host claims pads in BB_OE (`0x2028`), sets each one
push-pull or open drain in BB_OD (`0x2029`), and drives them from
BB_VAL (`0x202A`) or with command 7, which also samples all eight pads in
the same strobe; PINS (`0x202B`) reads them live. Pads the host does not
claim stay with the fabric and keep its cycle timing. The chip takes a
command every ~8 clocks (two for the strobe synchronizer), so the host's
own loop sets the bit-bang rate; the regression runs 1-Wire at overdrive
speed this way beside fabric programs.

To run a protocol: hold the fabric (reset state), write its configuration
bytes, write the PE parameters, release the hold, set run, then move data
through the SRAM streams or the per-shifter receive registers. Run
`make sim` for the regression that runs every compiled program this way.

## External hardware

The four protocol pads are `uio[0]`, `uio[5]`, `uio[6]` and `uio[7]`
(pads 0-3). Each is an input until a program drives it, open drain or
push-pull as configured. All pins are 3.3 V and not 5 V tolerant.

- **I2C, 1-Wire and other open-drain buses:** 2.2-4.7 kOhm pull-ups to
  3.3 V; 5 V devices need a bidirectional level shifter.
- **PS/2:** a bidirectional level shifter with pull-ups to 5 V on the
  device side.
- **Low-speed USB:** 27-33 Ohm series resistors and a 1.5 kOhm (device) or
  15 kOhm (host) termination; a buffer for longer cables.
- **10BASE-T:** a 40 MHz clock, a line driver, a resistor network and
  magnetics for transmit, and a comparator with squelch for receive.
- **UART, SPI, JTAG, SWD:** direct connection to 3.3 V devices.

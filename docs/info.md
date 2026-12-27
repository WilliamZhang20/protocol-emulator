<!---

This file is used to generate your project datasheet. Please fill in the information below and delete any unused
sections.

You can also include images in this folder and reference them in the markdown. Each image must be less than
512 kb in size, and the combined size of all images must be less than 1 MB.
-->

## How it works

GRID12 runs compiled protocol programs on a 3 × 4 array at up to 50 MHz.
Each site has a switch for fixed event paths. Two 1 KiB SRAM banks buffer
stream data. The host writes a contiguous 896-byte configuration while
the array is held. Each timer, serial or flexible site selects one of four
local instructions when its current operation completes or an event fires.

| Row | West | Centre west | Centre east | East |
|---|---|---|---|---|
| 0 | Logic | Timer | Serial | Logic |
| 1 | Serial | Logic | Flexible | Timer |
| 2 | Timer | Flexible | Logic | Serial |

## How to test

Use the host interface on `ui_in`, `uo_out` and `uio[4:1]`. Protocol pads are
`uio[0]` and `uio[7:5]`. Nibble mode adds four inputs and four outputs.
Load all configuration bytes, including zeros, before releasing the array.
Run `make temporal-coverage` for pin-level simulations with independent peers.
The repository includes the full register map in `docs/HOST_LINK.md`.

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

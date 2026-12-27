![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg) ![](../../workflows/fpga/badge.svg)

# Spatial Protocol Emulator

This Tiny Tapeout chip (IHP SG13CMOS5L) runs serial protocols from a
compiled configuration. The host loads the array and accesses two 1 KiB
SRAM banks through the chip pins.

## GRID12 spatiotemporal branch

The [GRID12 implementation and programming guide](architecture/grid12/README.md)
covers the 3×4 array, PEak controller, local program format, compiler and
physical flow. Four logic, three timer, three serial and two flexible PEs
share 12 switch boxes. Pin events use fixed routes. Stream traffic uses
two memory islands with ready/valid byte transfers.

Run `make temporal-check temporal-synth-check`, then `make temporal-regression`
for both host formats. Use `make temporal-full` for the long Ethernet cases
and `make temporal-i3c SPATIAL=/path/to/spatial` for fractional clocks.
GRID12 needs its own compiled images and placement profile.

## Running the chip

The [hardware index](architecture/README.md) links each block to its PEak source.
Use the [host link](docs/HOST_LINK.md) to load [revision 3 images](architecture/grid12/config/README.md).
The [98 fixtures](architecture/grid12/fixtures/) run without an external compiler.
Run `make temporal-coverage` for the 14 additional regression plans.
The [sigrok trials](experiments/sigrok/blind/) exercise independent wire decoders,
fault injection and cycle-level pin checks.

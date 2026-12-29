![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg) ![](../../workflows/fpga/badge.svg)

# Spatial Protocol Emulator

This Tiny Tapeout chip (IHP SG13CMOS5L) runs serial protocols from a
compiled configuration. The host loads the array and accesses two 1 KiB
SRAM banks through the chip pins.

## GRID12 spatiotemporal branch

The C++ MLIR compiler and simulator live in the sibling checkout at
`../protocol-emulator-compiler/backend/grid12`. This repository owns the
PEak hardware, generated RTL, physical design and hardware verification.

The [GRID12 implementation and programming guide](architecture/README.md)
covers the 3×4 array, PEak controller, local program format, compiler and
physical flow. Four logic, four timer and four serial PEs
share 12 switch boxes. Pin events use fixed routes. Stream traffic uses
two memory islands with ready/valid byte transfers.

Run `make temporal-check temporal-synth-check`, then `make temporal-regression`
for both host formats. Use `make temporal-full` for the long Ethernet cases
and `make temporal-i3c` for fractional clocks.
GRID12 needs its own compiled images and placement profile.

## Running the chip

Use the [host link](docs/HOST_LINK.md) to load [revision 7 images](architecture/programming/README.md).
The [98 fixtures](architecture/verification/vectors/) run without an external compiler.
Run `make temporal-coverage` for the 14 additional regression plans.
Run `make -j2 rtl-coverage` for [whole-chip coverage and missed points](test/README.md#whole-chip-coverage).
The [sigrok trials](experiments/sigrok/blind/) exercise independent wire decoders,
fault injection and cycle-level pin checks.

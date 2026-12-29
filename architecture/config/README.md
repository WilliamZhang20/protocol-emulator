# GRID12 configuration stream, revision 7

```
host byte or nibble link
          |
  address cursor + PEak loader (2 state bits) ---- image valid
          |                                           |
  staged address, byte and strobe                 mesh hold
          |
          +----- west row links ---- P0/1, P4/5, P8/9 and their switches
          +----- east row links ---- P2/3, P6/7, P10/11 and their switches
          +----- peripheral decode ---- pads, framing and stream controls
```

The host serializes the image in byte order. The cursor reuses the host
address register. Bytes 0–767 select one PE and bytes 768–851 select one
switch. Both use the registered [row links](pages.md#physical-delivery).
Peripheral fields still use the staged boot bus. The boot image occupies
no SRAM space. Runtime parameter writes update a 16-bit register in the
selected island on the same edge as the host commit.

## Reset and pad ownership

Assert `rst_n` low at power-up. Either `rst_n=0` or `ena=0` disables the
bidirectional drivers and forces both output data buses low without a clock.
The dedicated outputs remain driven low. Observe the cell's minimum reset
pulse width. After both inputs return high, leave the host strobe low for
two rising edges before issuing commands. A stopped clock keeps the pads
isolated. The two release flops hold the host and fabric in reset across
those edges, including when the entire reset pulse occurred between clocks.

## Load a complete image

1. Write CTRL at 0x2000 with 6 (14 in nibble mode) to hold and arm.
2. Set the address once to 0x1000. Send 896 auto-incrementing write commands
   through 0x137f, including zero bytes. Respect host busy. Idle cycles and
   command 6 for the high nibble are safe. An intervening seek, read or
   early release invalidates the prefix. Restart from step 1 after an abort.
3. Release with CTRL 0 (8 in nibble mode), poll status bit 7 at 0x2001,
   then set CTRL bit 0 to run. A further held configuration write after
   the last byte invalidates the image. Reset requires a fresh load.

Recompile old sparse load files. Cold loads take more host transactions
and the load JSON grows. The check enforces order and length. It cannot
detect wrong data in a correctly sized stream. Clear logically invalidates
the old image without erasing it. The small SG13 resettable latch has its
reset tied inactive. Mesh outputs stay held until release. Explicit host
bit-bang ownership remains available.

## Selection evidence

Run `make temporal-area temporal-loader-area LIBERTY=...` with the PEak
environment and SG13 typical library. Areas are mapped standard cells in
µm², excluding SRAM macro area and physical routing.

| Full design | Area |
|---|---:|
| Previous GRID12, sparse clear | 449,453 |
| Ordered stream, encoded cursor | 449,638 |
| Ordered stream, 14-stage page token | 450,828 |
| Compact reference benchmark | 450,141 |
| Original benchmark | 465,772 |

Across all ten contiguous address splits, three high bits and eight low
bits gave the smallest encoded design in this mapping run. The four-low-bit
version used 449,709 µm². ABC mapping varies with source and tool versions.

For a separate dense 512-bit bank, indexed latches used 14,660 µm²,
one-hot byte selection used 19,278 µm², and serial flops used 25,082 µm²
even with an ideal shift clock. These bank probes exclude the host.
The page trial generates temporary RTL under build/loader.

`make temporal-safety` includes the [loader proof](../verification/prove_loader.py).
The chip_configuration_interlock cocotb test uses only the host and pins.

## Live instruction refill

See [two-row paging, host registers 0x2060–0x206B and native MLIR examples](pages.md).

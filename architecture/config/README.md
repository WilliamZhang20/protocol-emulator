# GRID12 configuration stream, revision 7

```
host byte or nibble link
          |
  address cursor + PEak loader (2 state bits) ---- image valid
          |                                           |
  staged address, byte and strobe                 mesh hold
          |
          +----- local decode ---- PE operation and route latches
          +----- local decode ---- switch and pad latches
          +----- local decode ---- stream control latches
```

The host serializes the image in byte order. The cursor reuses the host
address register. A staged bus still fans out to local decoders. No shift
clock traverses the array. Configuration occupies no SRAM space. Both SRAMs
remain available for protocol data. Runtime parameter writes are separate.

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

See [two-row paging, host registers 0x2060–67 and native MLIR examples](pages.md).

# Configuration loader area experiments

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

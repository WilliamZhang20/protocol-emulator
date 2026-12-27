# GRID15 receive pages and split outputs

The default image remains 8,848 bits. Zero in bytes 329–333 preserves
the linear secondary writer and the six configurable pad drivers. The
[northwest routing candidate](../experiments/transactions/pads/NORTHWEST.md)
has its own incompatible routing contract. Its previously measured physical
results predate the additional outputs and integrated SRAM pages.

## Receive pages

Byte 329 bits 0–4 select S6, S7, S9, S10 and S13 respectively. Set exactly
two bits, including the configured secondary receiver and excluding the
primary receiver. A zero or malformed mask leaves linear mode selected.

| Source | SRAM bytes | Committed count, low then high |
|---|---|---|
| Primary writer | 1024–1535 in this layout | Existing primary registers |
| Secondary receiver | 1536–1791 | 0x2050–0x2051 |
| Additional receiver | 1792–2047 | 0x2052–0x2053 |

Release mesh hold, set the secondary writer base to 1536 and length to 512,
then issue the standard start command at 0x204C before run. Other windows
do not arm the pages. Keep readers and the primary writer out of that
reservation. Each page captures raw bytes up to 256 without wrapping.
The writer skips full pages. A slow consumer can still lose later arrivals.
Only a successful SRAM grant increments a committed count. For one run,
read low then high and use 256 if high is one. The total is available
at 0x204D–0x204E. Done means both pages are full. Stopping run permits
a pending write to drain. Hold resets counts and disarms the writer.

The chip-side [image builder](../tools/grid15_images.py) applies
[page binding](../tools/rx_pages.py) to eligible bounded fixtures. Existing
two-entry host queues remain available. There are still two physical banks,
two readers and two writer clients. No per-PE memory ports were added.

## Eight simultaneous outputs

The host retains control. In nibble mode the protocol uses four bidirectional
pads on UIO 0, 5, 6, 7 and four input/output pairs on UI and UO 4–7.
Assign six ordinary drivers to pads 0–5. Two optional connections drive
split outputs 6 and 7 from switches 0 and 1 respectively.

| Byte | Function |
|---|---|
| 330, 332 | Bit 7 selects the extra driver, bit 6 inverts data and bits 4–0 select data |
| 331, 333 | Bits 4–0 select output enable |

Each selector uses 0 and 1 for constants, 2–5 for local PE signals and
6–19 for arrivals in east, west, north, south order. Leave reserved bits
clear. An enabled extra driver supersedes ordinary routing to that pad.
Host bit-bang ownership stays highest priority. Disabled split outputs
idle high. With the full-width host, UO 4–7 still carry host data.

## PE census

Run `python3 tools/pe_usage.py DIRECTORY` on one mapped hex image per
workload. Count a compute site when a PE-specific sink or configuration
field is nonzero. Shared CRC, switch, word and I/O fields are excluded.
This measures configured sites, not cycles spent active. A completely
zero-encoded operation would be invisible.

| Corpus | Images | Logic / 3 | Timer / 7 | Shifter / 5 | Mean / 15 | Median |
|---|---:|---:|---:|---:|---:|---:|
| All mapped | 1354 | 1.12 | 4.71 | 3.18 | 9.01 | 8 |
| Generated combinations | 1289 | 1.12 | 4.83 | 3.27 | 9.22 | 8 |
| Other workloads | 65 | 1.18 | 2.18 | 1.49 | 4.86 | 4 |

Of 1,376 attempted workloads, 22 had no mapped image. All seven timers
were occupied in 529 mappings, all three logic PEs in 272 and all five
shifters in 108. Only 35 used all 15 sites. Logic-site counts agreed with
the independent LUT witnesses on all 1,354 images.

## Timing-aware track selection

[The image builder](../tools/grid15_images.py) also runs a guarded
[lane-selection pass](../tools/grid15_timing.py). For a two-hop east route
from switch 6 through 7 to shifter 9, it uses track 1 on both links when
the original route uses track 0 exclusively and the alternate is free.
It checks turns, sinks, return signals and CRC taps before moving the route.
Both the configuration vector and host writes change together.

Using the routed netlist and nominal SPEF from [run 52025106338](https://github.com/WilliamZhang20/protocol-emulator/actions/runs/52025106338),
SPI slow-corner setup slack in ns was as follows. Rows select the first
track and columns select the second.

| Track | 0 | 1 | 2 |
|---|---:|---:|---:|
| 0 | −0.1558 | 0.6048 | −0.1790 |
| 1 | 1.7741 | 2.4476 | 1.7683 |
| 2 | 1.7260 | 1.9048 | 1.7168 |

The 55-image, three-corner replay with full switch chains at 50 MHz had
minimum setup slack 0.7006 ns and minimum hold slack 0.2554 ns.
Keep configured STA enabled on every new layout. Track delays depend on routing.

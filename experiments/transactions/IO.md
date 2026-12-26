# GRID15 edge I/O study

The production mux now selects a bank of eight, then a bit in that bank.
It retains all six value/enable pairs and their selector encodings.
`pad_rows.v.in` preserves the old cone for the equivalence proof.

## Whole-chip comparison

Both builds use the same upper_deep floorplan, SG13CMOS5L libraries and
20-thread placement flow. The revised build includes packet checks and
SRAM replay. Global routing starts directly from CTS in both builds to
compare wiring before timing repair.

| Measure | Original | Revised |
|---|---:|---:|
| Production synthesis cell area (µm²) | 479,474 | 477,667 |
| After CTS, standard cells (µm²) | 545,000 | 543,108 |
| Global route wire length (m) | 3.259 | 3.301 |
| Global route overflow | 0 | 0 |

The design trades 1.3% more estimated wire for a net reduction of 1,892 µm²
in placed standard cells. The die outline is unchanged. Raw post-CTS
global routes have no detailed routing, hold repair or extracted parasitics.
Across 84 image-specific clock-path reports, worst setup was +2.0712 ns
and worst hold was −0.1205 ns. These comparisons do not establish signoff.

With no image case analysis the slow-corner clock-path setup slack changed
from −9.9568 to −9.8145 ns, and fast hold from −0.1260 to −0.1205 ns.
The fabric exposes paths across mutually exclusive configurations in
this analysis. Retain both the unrestricted and image-specific checks.
At the slow corner the minimum slack to bidirectional output data fell from
+7.5076 to +6.9553 ns, output enable moved from +7.4304 to +7.4484 ns
and dedicated output data from +6.3674 to +7.1809 ns.

The compiler mapped the same 1,354 of 1,376 inputs. All 1,350 unaffected
images were byte-identical. USB OUT released a timer/counter and a qualified
edge detector by moving the SE0 width and dual-high tests into the common
guard. Raw USB RX uses one previously idle CRC engine to validate DATA.
The standard pin regression ran 80 programs. All passed. The four skipped
entries are the slow coded Ethernet TX sessions and experimental cases.

## What survives synthesis

Flattening edge_io with GRID15 and UNITS=3 in Yosys produced identical bit
IDs for all three copies of meta, sync and prev. There are 24 shared sampling
flops, 12 event registers and 12 sticky seen bits. Rewriting the input path
to share sampling explicitly offers no additional flop savings in this run.
The edge_io block alone mapped to 9,258 µm², excluding source selection.

## Output selection

Isolated Yosys/ABC mapping in SG13CMOS5L typical 1.20 V, 25 °C. Each design
supplies 12 one-bit results, value and enable for six channels. The current
design has 36 kept row buffers. Flat and banked alternatives omit those
buffers. Estimates exclude placement, wire delay and added physical buffers.

| Selector organization | µm² | Unassignable images / 1,354 |
|---|---:|---:|
| Current row reduction | 11,592 | 0 |
| Flat indexing | 10,316 | 0 |
| Eight banks of eight, then bit select | 8,963 | 0 |
| Two channels per pair of rows | 8,464 | 0 |
| One per row plus three global | 8,409 | 0 |
| Two per row only | 5,245 | 181 |

SAT miters proved the two unrestricted alternatives identical to the
current output selectors for arbitrary local signals and configuration
bits, treating fabric taps as ideal buffers. The restricted cases use
bipartite assignment of whole output channels, retaining each program's
PE placement. A legal assignment still needs compiler support and repacking.
No tested image used six outputs. Three global channels and one per row
cannot serve five simultaneous outputs all sourced from one row.

## Reproduce

From the compiler checkout, give the census a fresh proof directory.

    python3 experiments/arch_study/grid15_census.py /tmp/io-results.json --cli "$SPATIAL_FRONTEND" --jobs 8 --proof-dir /tmp/io-images

From the ASIC checkout run

    python3 experiments/transactions/io_study.py "$LIBERTY" /tmp/io-images

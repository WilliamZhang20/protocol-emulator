# Lossless LUT4 input packing

The opt-in COMPACT_LOGIC implementation preserves the switch-grid logic PE's cycle-level function
for a fixed program after reset. Keep all eight LUTs, eight q registers,
four host flags, input enables, initial values and the original control
actor. No pin, feedback index, sink or placement changes are needed.

## Encoding and proof

Each LUT uses 36 bits. Bits 0–15 are the truth table, 16–31 are four
4-bit selectors in pin order, 32–34 are enable and bit 35 is initial q.
The actor still uses the original low 112 bits and mode bit 343.
The eight LUTs fit in bits 0–287, leaving bits 288–342 unused.
The original LUTs already left 23 of these bits unused.

There are 18 dynamic sources (six sinks, eight q bits and four host flags).
Pin i can see all except sources 3i through 3i+2. Code 15 is zero.
An individual source can use at least three pins. Any set of one to three
distinct sources therefore has enough pins. Four distinct sources together
can use all four pins because no pin excludes more than three sources.
Hall's matching condition holds for every subset. Constants and duplicate
inputs require no additional pins.

The translator chooses a matching, then for every new truth-table index
reconstructs the old index using the matched bits, repeats and constants.
It copies the addressed bit. Thus every input valuation yields the same
result. Unchanged initialization and enables imply equal q on every cycle
by induction, including feedback. Actor logic is unchanged. This applies
to loaded configurations, not partially written images or live mode edits.

## Chip simulation

The standard build keeps the existing format. Select COMPACT_LOGIC at
compile time and use images marked lut36-v1 with that build. The image
length and host protocol stay fixed. The compact encoding is incompatible
with legacy LUT images. Mode selection is static and adds no hardware mux.

Run from the RTL root with the cocotb environment active and the compiler
checkout alongside. The destination must be new.

```sh
work=$(mktemp -d)
python3 experiments/switch_grid/compact_logic/prepare.py \
    experiments/grid_fabric/reorg/compiled_sw "$work/images"
CHIP_COMPILED="$work/images" CHIP_PROGRAM=usb make -C test SIM=verilator \
    COMPACT_LOGIC=1 COCOTB_TEST_FILTER=chip_compiled_programs
```

The preparation step translates the .hex vector, marks .mesh.json with
the new logic format, copies the peer tests in .plan.json, and regenerates
.load.json with the compiler's host sequence writer. Source snapshots
stay unchanged. The compiler can generate its normal switch-grid image
before this post-pass. Do not use the raw compact.py hex filter twice.

## Reproduction

From this directory run the following commands with Python, Verilator
and Yosys. Use the IHP sg13cmos5l typical 1.20 V 25 C Liberty file.

```sh
python3 verify.py
python3 area.py "$YOSYS" "$LIBERTY"
python3 optimize.py "$YOSYS" "$LIBERTY"
```

The Python check exercises 20^4 selector tuples and all 16 input patterns
using four address-bit truth tables. Since the rewrite copies a single
selected bit per output table entry, the address test covers any table.
Verilator compares the two cores for 128 cycles each on 273 tile configs
from 91 images plus 10,000 generated configurations. This is core testing,
not end-to-end protocol simulation.

| Isolated synthesis with Yosys 0.66 | Three logic tiles (µm²) |
|---|---:|
| Original | 82,221 |
| Share six registers only | 81,923 |
| Compact selectors only | 74,454 |
| Compact and share six registers | 73,970 |

Use compact selectors alone. The shared-register variants are area probes
only. They change inactive state and may change behavior on mode changes.
The estimates include tile configuration and sink muxes with one corner
and two edge tiles. Physical timing, routing, whole-chip savings and
end-to-end firmware loading require separate validation.

## Further experiments

Zero-padding the actor's event and output inputs in place of range
checks saved 51 µm² across three tiles. Gating inactive updates saved
24 µm² and changes inactive state. Both are small relative to normal
mapping variation, so neither is enabled. In the image packer, unused LUT
pins select code zero. The truth table ignores these pins. Across 62
local full-width images this reduced host load operations from 6,159
with code 15 to 6,096 with code zero (legacy 6,141).

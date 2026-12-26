# GRID15 logic PE experiments

The dual-CRC32 generator selects rotated data and flag wiring with four
independent output selectors (lut30-paired-v2). The original GRID15 build
retains its straight wiring and lut30-cascade-v1 images. Recompile dual-CRC
programs before use. Full-chip timing and routing remain to be verified.
[Dual-CRC PE diagram](GRID15_LOGIC_PE.svg)

## Hardware

LUT k reads fabric data input (i+k) mod 6 in place of input i for i=0..5.
It reads host flag (j+k) mod 4 in place of flag j. Feedback registers,
the remaining data inputs and the truth table encoding stay fixed.

| LUT configuration | Selection |
|---|---|
| 240+j | Expose Q[j+4] on output j. Highest priority. |
| 244+j | Otherwise expose Q[(j+1) mod 4] instead of Q[j]. |
| 248 | Enable codes 5 and 6 use inputs 6 and 7 instead of 4 and 5 across the tile. |

The compiler tries the original pairs first. The extended search reserves
distinct public registers and assigns the remaining registers to private
state. It remaps feedback, enable codes and routed inputs together. Control
mode retains fixed outputs. The four wires can expose 46 distinct sets of
four registers at a fixed placement, up from 16. Existing paired images
with bits 244–248 clear retain their original meaning.

Cascade replaces the first choice of the fourth data mux of LUT j with
the combinational result of LUT j+4 when enabled. The links go one way
from the upper four LUTs to the lower four. Enable inputs stay independent.
The direct output registers remain in place. The paired controls use
logic configuration bits 240–243 and cascade uses 244–247, inside the
existing image width. A changed wiring pattern requires a different image.

## Results

| Variant | Tile area (µm²) | Register path (ns) | Source to register (ns) | Local fits /600 | Generated programs /200 |
|---|---:|---:|---:|---:|---:|
| Stock | 20,637 | 2.195 | 2.758 | 204 | 185 |
| Rotate data and flags | 20,626 | 2.199 | 2.775 | 467 | 199 |
| Rotate + shared bank | 20,772 | 2.313 | 2.822 | 570 | — |
| Rotate + independent pairs | 21,052 | 2.177 | 2.741 | 595 | 200 |
| Cascade alone | 20,595 | 2.836 | 3.301 | — | — |
| Rotate + pairs + cascade | 20,925 | 2.926 | 3.355 | — | — |

Yosys and ABC mapped the isolated tile including its sink muxes and
configuration latches to typical IHP SG13CMOS5L cells. OpenSTA used
slow 1.08 V, 125 °C cells, ideal clocks, zero input delay and no wire
parasitics. Values are data arrival times. These paths exclude loading
from the rest of the fabric. Mapping variation can offset small additions
in a single synthesis run. No physical area savings are claimed.

The local test chooses four simultaneous four-source functions using four
external signals, four visible registers and 0, 1 or 4 available flags.
Each group has 200 seeded draws. Exhaustive assignment allows arbitrary
input and visible-output permutations with fixed flag identities. It excludes
logic simplification, private mirrors and routing. The separate source test
compiles 200 four-register programs through the actual compiler, including
its simplifications and routing. All 185 baseline successes were retained.

Stock, rotation and independent pairs each mapped the same 1,347 of 1,373
repository workloads with identical census records. Both experimental
variants passed 144 chip-pin test executions each across normal and narrow
loads, including repeated host delay cases. The pairs test preferentially
selected Q4–Q7. The combined RTL passed 4,096 randomized clock cycles
against a behavioral model. Cascade and the shared bank have no compiler
integration in this study. The additional 0.73 ns on the combined register
path makes cascade a separate timing decision.

## Checking the implementation

Run `make logic-check` to verify PEak regeneration, the base LUT model
and compatibility with the original GRID15 logic. The paired regression
checks all register and output bits over 4,096 randomized clock cycles.

```sh
iverilog -g2012 -DLUT_CASCADE -o /tmp/paired src/logic_pe.v architecture/logic/paired_tb.sv
vvp /tmp/paired
```

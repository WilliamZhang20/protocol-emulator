# Peripheral CRC connection blocks

Study against ASIC 1b95e61 and compiler dcb4a14. Keep both CRC32 engines
above SRAM and all 15 fabric sites available. Each engine can listen to
18 existing tracks plus 12 buffered events. The main engine picks five
inputs and the auxiliary picks four. Each injects through one switch.

Switch numbers run left to right from S0–4, S5–9, S10–14. Tap horizontal
links between the outermost two columns on each side across all three
rows. On the left, exchange one eastbound tap in each of the upper two
rows for two S11 northbound taps. That gives CAN a restart path alongside
three serial signals. Return through S5 and S3, leaving S4 and S9 available
for shifter injection. CRC feedback stays inside each engine.

| Inputs and return sites | Mapped CRC cases | Total track segments | Max hops |
|---|---:|---:|---:|
| Production S7 / S3 | 7/7 | 208 | 4 |
| Nearest corners S0 / S4 | 4/7 | — | — |
| Two sites per side S0+5 / S4+9 | 5/7 | — | — |
| Production taps, return S5 / S3 | 7/7 | 208 | 4 |
| Edge taps, return S7 / S3 | 7/7 | 200 | 4 |
| Edge taps S0+5 / S3 | 7/7 | 193 | 4 |
| Edge taps S5 / S3 | 7/7 | 191 | 4 |

Counts cover whole programs. The seven are those with explicit CRCs
that already map. Plain ethernet_tx fails lowering on both versions.
For S5 / S3 the counts change as follows.

| Program | Production | Edge taps |
|---|---:|---:|
| crc_link_trace | 10 | 5 |
| ethernet_rx | 21 | 22 |
| ethernet_tx_coded | 18 | 16 |
| usb | 33 | 32 |
| usb_device | 50 | 50 |
| usb_device_in | 69 | 59 |
| can_window | 7 | 7 |

usb_device increases from three to four hops on its longest route.
All 1,373 census outcomes agree (1,347 mapped, 15 lowering failures,
11 capacity failures). Verilator passed 80 standard chip-pin replays,
eight held-out plans including CAN, and corrupted USB packet/retry
checks in both stream widths. Standalone Yosys/ABC mapped standard-cell
area excluding SRAM was 456,378 vs 455,894 µm², effectively equal.

## Reproduce in isolation

Use a fresh shell with the compiler's CIRCT_PREFIX and Rust dependencies.
Set ASIC and COMPILER to absolute checkout paths. The study preserves
the image length and contract string but changes selector encodings.
Never load these images on production hardware. Only both-all-one.json
has matching RTL. The other JSON files are mapper-only comparisons.

```sh
set -eu
study="$ASIC/experiments/switch_grid/pe_area/crc_local"
work=$(mktemp -d)
cp -R "$COMPILER/backend" "$work/"
(cd "$work" && patch -p1 < "$study/mapper.patch")
OUT="$work/spatial-ir-tool" LIB="$work/libspatial_frontend.so" BIN="$work/spatial-window" \
    sh "$work/backend/circt/build.sh"
export SPATIAL_WINDOW="$work/spatial-window" SPATIAL_CIRCT_LIB="$work/libspatial_frontend.so"
cd "$COMPILER"
cargo build --locked
export SPATIAL_FRONTEND="$COMPILER/target/debug/spatial"
unset CRC_STUDY
python3 experiments/arch_study/grid15_census.py "$work/base.json" --cli "$SPATIAL_FRONTEND"
export CRC_STUDY="$(cat "$study/both-all-one.json")"
python3 experiments/arch_study/grid15_census.py "$work/edge.json" --cli "$SPATIAL_FRONTEND"
python3 "$study/../prepare_dual.py" "$work/rtl"
(cd "$work/rtl" && patch -p1 < "$study/rtl.patch")
images="$work/rtl/experiments/grid_fabric/reorg/grid15"
python3 "$ASIC/tools/grid15_images.py" --compiler "$COMPILER" --output "$images"
for mode in compiled_sw compiled_nibble_sw; do
    make -C "$work/rtl/test" SIM=verilator CHIP_COMPILED="$images/$mode" \
        COCOTB_TEST_MODULES=usb_crc_pins
done
```

Each input pair is a switch and outgoing slot. Negative slots encode
local outputs as −1 minus the output index. Return entries give switch,
slot, engine ID and configuration bit offset. Unset CRC_STUDY restores
production graph construction in the patched compiler.

## Physical decision

Retain production S7 / S3 for now. The edge design improves logical
routing but increases chip wire length and concentrates support logic.
The results below are one matched pair (Slurm 3208305, IHP SG13 CMOS
5L, upper_deep, 20 ns, CTS then global routing with estimated parasitics
before timing repair). Both passed placement repair and had zero global
routing overflow. Neither has signoff timing from this screen.

| Metric | Production | Edge S5 / S3 |
|---|---:|---:|
| Main CRC to return switch, centroid Manhattan distance (µm) | 1,088 | 528 |
| Auxiliary CRC to S3, same measure (µm) | 587 | 572 |
| Chip global wire length (µm) | 3,616,833 | 3,688,941 |
| Setup slack (ns) | +1.253 | +1.526 |
| Hold slack (ns) | −0.090 | −0.108 |
| Support area inside grid (µm²) | 6,040 | 7,718 |
| Peak support area in a 200 × 200 µm window (µm²) | 1,787 | 3,100 |

Centroids use area-weighted cell centers. Support figures use
support_report.measure on the CTS DEF with interior (152, 4, 1572, 500).
The local distance is a proxy, not the length of a routed net. A single
placement cannot separate topology effects from placement variation.
Mapper-only controls isolate the changes. Moving the return alone
saves zero segments overall. Changing the reads alone saves eight.
Combining them saves seventeen. No physical result is inferred for
the two controls.

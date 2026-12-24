# GRID15 Edge shifter and CRC comparison

All variants keep the production 3 × 5 owner map, 15 switches, cascade LUTs,
two DMA channels, two edge SRAMs and 8,848 configuration bits. Generated
variants live under `build/edge_study`. The production RTL is unchanged.

## Results and decision

Advance **byte-uniform** to a routed trial. It keeps full coding and late
receive on all four ports, supports every observed initial write and costs
122 µm² (+0.03%) relative to production. Keep **late-uniform** as the
area candidate if linked transmit tails can be restricted to cell 7.
It saves 2.13%. The unrestricted uniform and external variants cost
about 1.35% and have nearly identical mapped areas. Extraction alone
gives no meaningful area advantage.

Yosys/ABC standard-cell area excludes SRAM macros. Slack is in ns at
20 ns with ideal clocks, slow standard cells and SRAM, no wire parasitics,
and no placement, resizing or program-specific case analysis. The last
two columns cover register paths between the two PE groups in each
direction, including any fabric paths. Negative whole-chip values are
violations in this screen. Every worst path starts at host.hold. The
byte-uniform trial needs particular attention there. These figures do
not supersede production signoff.

| Profile | Area µm² | Change | Chip slack | Shifter → CRC | CRC → shifter |
| --- | ---: | ---: | ---: | ---: | ---: |
| base | 416,450 | +0.00% | -1.041 | 8.572 | 7.730 |
| mixed | 400,927 | -3.73% | -0.420 | 9.359 | 8.342 |
| late | 404,790 | -2.80% | 0.192 | 8.789 | 8.112 |
| wide | 409,827 | -1.59% | 0.156 | 8.168 | 8.766 |
| tails | 415,139 | -0.31% | -0.034 | 8.664 | 8.129 |
| byte | 411,604 | -1.16% | -0.559 | 8.527 | 7.223 |
| uniform | 422,061 | +1.35% | -1.896 | 8.585 | 6.814 |
| external | 422,106 | +1.36% | -2.029 | 8.523 | 6.716 |
| late-uniform | 407,568 | -2.13% | 0.895 | 8.913 | 7.679 |
| wide-uniform | 411,350 | -1.22% | -1.366 | 9.012 | 7.025 |
| tails-uniform | 418,864 | +0.58% | -1.611 | 8.103 | 7.550 |
| byte-uniform | 416,571 | +0.03% | -2.189 | 8.523 | 6.867 |

The external, late-uniform, wide-uniform, byte-uniform and tails-uniform
variants each passed 124 pin-test executions across both host modes.
Slurm jobs 3197933 and 3197952 ran the pin tests. Job 3197986 replayed
all 12 synthesis runs and job 3197994 reported timing.

## What changes

Cell 7 always retains the full shifter. The other three cells use one of
the following profiles. The names match the study command.

| Profile | Frame bits | Late RX | Coder features on cells 9, 10 and 13 |
| --- | --- | --- | --- |
| base | 1–16 | yes | All |
| byte | 1–8 | yes | All |
| tails | 1–16 | yes | All except Manchester and the seven-bit CRC skip count |
| wide | 1–16 | yes | Stuffing, NRZI and direction |
| late | 1–8 | yes | Stuffing, NRZI and direction |
| mixed | 1–8 | no | Stuffing, NRZI and direction |

The last three profiles remove local tail sequencing on three cells.
Selecting one of those cells as the CRC source cannot restore the missing
transmit feature. A full-size frame in the wide profile does not imply
a full bit coder.

The production CRC is wired directly to cell 7. The uniform variant
selects one registered absorb/data/emit triple and returns tail and
residue status to the same shifter. The external variant extracts the
arithmetic into a separate mesh instance. Five fabric inputs and two
published results still use cell 6. Both keep fabric mode and one CRC
state. Neither allows concurrent independent CRC calculations.

In the two experimental variants, write cell 6 register 6 bits 13–12 as
0, 1, 2 or 3 for cells 7, 9, 10 or 13 respectively. Retain the existing
east-link encoding in both the configuration image and shape register.
Zero selects the legacy path. Select the port before starting a frame.
The compiler still emits the legacy selection. Existing software that
used reserved bits as don't-care values needs review.

## Placement implications

The production layout puts C6 at (0,2). Its Manhattan distances to
H7, H9, H10 and H13 are 1, 4, 6 and 5 grid steps. A four-way connection
gives equal access but very different wire lengths. An engine near the
centre (2,1) would have distances 2, 1, 3 and 2, plus three steps back
to the word endpoint. That position already contains timer 3. These
are geometric estimates. The external experiment has no placement
constraint and flattening can erase its hierarchy. Reusing the entire
slot requires moving or sharing the endpoint's selectors, local outputs,
host addressing and status logic.

## Verification

The screen checks initial parameter writes in 91 cascade fixtures and in
the 1,239 successful native GRID15 builds out of 1,373 sources. Every
profile accepts all these initial shifter writes. No native load uses
CRC shape bits 13–12. The check does not cover arbitrary later host
writes. Reduced tiles mask unsupported bits. A production change needs
compiler capability checks and a host contract for every update.

Each reduced profile runs the existing reset, output and state-preservation
SAT checks with the reference constrained to its permitted writes.
The standalone Icarus test substitutes a shifter port stub and injects
all 4,096 event vectors for each combination of four port choices and
four static link encodings. It checks the event mux and selected return
paths. The full Verilator pin tests use the real shifters and legacy
port selection. The new port selections still need end-to-end protocol
images before promotion.

## Reproduce

From the ASIC root with the local OSS CAD Suite, generated cascade
fixtures and the native compiler available, run the following commands.
Set the library variables to IHP typical 1.20 V 25 °C for synthesis and
slow 1.08 V 125 °C for the two timing libraries.

```bash
study=experiments/switch_grid/pe_area
python3 "$study/edge_census.py" --jobs 8
for p in base mixed late wide byte tails uniform external late-uniform wide-uniform byte-uniform tails-uniform
do
  python3 "$study/edge_study.py" "$TYPICAL_CELLS" "$p"
  CHIP_NETLIST="$PWD/build/edge_study/$p/chip.v" \
    SLOW_CELLS="$SLOW_CELLS" SLOW_SRAM="$SLOW_SRAM" \
    sta -no_init -exit "$study/edge_timing.tcl"
done
```

For pin tests, use a separate copy of the ASIC source and test directories
for each profile. Replace only `src/mesh.v`, `src/shifter_pe.v` and
`src/tile_shifter.v` there with the matching files in
`build/edge_study/<profile>/mixed/`. Point `SPATIAL_RTL_DIR` at that
copy and run the compiler's `tools/test_grid15_pins.sh`. Use a fresh
simulation build for each profile.

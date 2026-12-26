# Tiny Tapeout northwest I/O candidate

The 8×4 block is 1724.16 × 710.64 µm. All 43 signal pin labels in
the signed-off GDS at 21a761ca lie at y = 710.14 µm, spanning x = 29.76
to 191.04 µm. The candidate retains the same DEF template. These are
block ports inside Tiny Tapeout, not package pads.

```
    signal pins
    ▼▼▼▼▼▼▼▼▼
   ┌───────────────────────────────────────────────────────────┐
   │ CRC  edge I/O       host / configuration          aux CRC │
   │          memory and DMA control                           │
   │       ╭───── four nearby returns + two longer returns ─╮  │
   │       │                                               │  │
   │       *          *                        *           *  │
   │     [L0]───────[L1]───────[T5]──────────[T4]───────[S10] │
   │       *          │          │             │           │  │
   │ SRAM[T8]───────[L2]───────[T3]──────────[S9]───────[S13] │
   │       *          │          │             │           │  │
   │     [S6]───────[S7]───────[T12]────────[T11]───────[T14] │
   │      └─ inputs ──┘                                  SRAM │
   └───────────────────────────────────────────────────────────┘
```

Stars mark driver source switches. Each PE has an associated switch.
The SRAM macros occupy the sides. The diagram is schematic.

- The edge register seed box moves from x = 160–770 to 155–435 µm at
  y = 620–707 µm. The left CRC strip ends at x = 148. Placement guides
  release after global placement. Measure register positions in the DEF.
- Each row receives four programmable event signals at its first two
  switches. Selectors 20–23 read these directly. Other columns have no
  direct pin-event input. Eastbound tracks leaving columns 0 and 1 use
  codes 8–11 for the four events. This activates 18 previously masked
  configuration bits. The three west stream inputs remain available.
- Six outputs independently select data and enable at switch sites
  0, 1, 5, 10, 3 and 4. Each can still select its external pad. The two
  eastern returns let busy right-side PEs reach the pin cluster even when
  all westbound tracks are occupied. No new registered cycle is required.
- With PE placements fixed and global inputs, anchoring both drivers at
  each of sites 0, 1 and 5 mapped 960/1354 images. The final input and
  output arrangement maps 1354/1354, with all modeled sink identities
  and enabled driver controls checked. This is an in-sample routing study.
  The new bitstream has a distinct contract and must use matching RTL.

## Reproduce

Use the [pad experiment environment](README.md) with the original 84
pin fixtures. Select a new directory inside the chip checkout.

```sh
python3 test_pads.py
python3 -c 'from verify import audit; from pathlib import Path; import sys; audit(Path(sys.argv[1]), ("northwest",))' "$IMAGES"
out="$PYTHONPATH/build/io-study/release-northwest"
python3 candidate.py northwest "$out" "$fixtures/compiled_sw" "$fixtures/compiled_nibble_sw"
unset CHIP_COMPILED CHIP_CONTRACT
python3 "$out/tools/precommit_sim.py" --jobs 5
python3 pin_distance.py "$baseline_def" "$candidate_def"
```

The package updates src/config.json. If using a separate resolved flow
configuration, apply `python3 northwest.py path/to/run.json` to its copy.
Use the candidate's own synthesized latch map with cases.py. The same
[post-repair timing methodology](README.md) applies.

## Physical checks

The 1,187-instance edge group occupied an estimated 75% of the new seed
box. The placer anchored 270 sequential cells for global placement. The
following are distances measured after global routing from DEF cell
origins to the nearest point on the signal-pin span, in µm. They measure
proximity, not the length of a particular net.

| Design | First synchronizer median / max | Event register median / max | Initial total wire |
|---|---:|---:|---:|
| Production | 440 / 576 | 249 / 581 | 3,300,552 |
| Distributed | 247 / 591 | 380 / 603 | 3,089,268 |
| Northwest | 88 / 227 | 199 / 287 | 3,058,279 |

The matched LibreLane flow reported zero initial global routing overflow,
466,235 µm² synthesized cell area and 528,635 µm² after clock-tree
synthesis. It found 2,683 configuration latches, 18 more than distributed.
The die and SRAM dimensions are unchanged.

## Driver assignment and timing repair

Both assignment strategies passed all 52 regular and 28 split-pad Verilator
regressions. The standard exclusions in the [pad study](README.md) still
apply. On the same hold-repaired database, assigning the first available
driver in site order yielded a worst configured pad slack of +1.3874 ns.
Minimizing the maximum number of hops for each data/enable pair improved
that to +3.6165 ns. This is the implemented order, with the sum of hops
as a tiebreaker. It changed 68 of 84 configurations. Across 1,354 images
it added 8.67 switch selections on average (maximum 22).

Both orders initially passed hold but missed setup in four of 84 images,
with a worst slack of −0.3383 ns on split USB device IN. The shared path
runs from ena through the fabric to a register. Starting from repaired.odb,
initialize OpenROAD as in replay.tcl through estimate_parasitics. Set
SETUP_CASE to the generated split crc_link_trace Tcl file and source
setup_case.tcl. This performs physical setup repair with a 0.6 ns target
margin, incremental routing and supply checks. Start a **fresh** process on
setup.odb for replay.tcl so no case constraints carry over. This run added
two buffers, upsized one cell and swapped pins on one cell. No constraint
was relaxed. Both supplies passed connectivity checks.

After setup repair all 84 configured cases passed at 20 ns across three
corners. Worst setup was +0.3994 ns (split USB device IN), worst hold
+0.2352 ns and worst slow output +3.6165 ns. The measured standard-cell
area was 597,170 µm², 2.23% below the repaired production control. The
northwest design used an additional case-specific setup repair step.
Unrestricted setup (−10.1361 ns) and slow output (−9.5216 ns) still fail.
These are global-route RC estimates. Detailed routing, extracted timing,
DRC, LVS and native compiler encoding are outstanding. The default is unchanged.

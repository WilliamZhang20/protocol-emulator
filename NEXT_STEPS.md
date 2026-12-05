# Next steps and status (2026-12-04)

**Goal:** a Tiny Tapeout chip (IHP SG13CMOS5L) that runs serial protocols it
was never built for: a 3 x 5 actor fabric (stateful dataflow PEs, static
routing, state held in the PEs) that a general compiler targets from `.spt`
source.

## The line

- **Branch `baseline/c4-3x5`** is the one line of work. Every change starts
  from it and returns to it only after local verification and green CI.
- **RTL: candidate 4** (af68749). 15 cells:

  ```
            col 0     col 1    col 2     col 3   col 4
    row 0   logic     logic    logic     timer   timer
    row 1   timer     crc*     shifter   io      shifter
    row 2   shifter   io       timer     shifter timer
  ```
  `*` the CRC is also the word port. Eight overlapping 2 x 2 window
  switches, a word network, an RX holding FIFO per shifter, two SRAM banks
  at the die's left and right edges. Each cell is one tile module
  (`src/tile_*.v`).
- **Flow:** the cleanest measured physical repair (see the baseline commit
  message): CTS sink clustering 6, three antenna-repair iterations with a
  design repair after them, Metal3 blockages at the SRAM BIST tie pins. No
  placement regions.

## Three goals, kept apart

One goal is active at a time. Its branches are `track/<goal>/<topic>`, cut
from the line. Work on a parked goal waits.

### 1. Signoff-clean tapeout (ACTIVE)

**Done means**, on the exact GDS CI builds from the line:

- Tiny Tapeout precheck passes;
- detailed-route DRC 0, KLayout (IHP foundry deck) DRC 0, LVS clean;
- antenna 0;
- setup, hold, slew, capacitance and fanout: 0 violations at every corner;
- PDN connectivity checked after `Project.ExtendPowerStripes`.

The IHP SRAM macro is vendor IP. Findings that lie entirely inside its
footprint (full-GDS Magic markers; the 22 Magic illegal overlaps from its
LEF abstract vs GDS) are recorded as a vendor-IP waiver, not chased.

Measured on this RTL and flow (local run `bist_m3_ant3`): everything above
is 0 except **max fanout 1** (config-data net, five latches + antenna diodes
+ two buffers, 13 vs limit 8). Still to do:

1. CI on the line: confirm the local result on the CI-built GDS.
2. The fanout-1 net. Matched local jobs 3023831 / 3023947 (CTS 4 + post-GRT
   resizer, SRAM Metal4 obstruction clearance 0.22 / 0.50 um) were running
   at the takeover; port whichever signs off cleaner, nothing else.
3. IR drop: supply `VSRC_LOC_FILES` (pad power locations) so the IR report
   is real.

Rules: one flow change per run; replay from a saved ODB on Slurm (CPU
nodes, ~15 min for stages 35-49) before spending a 2 h full run; no RTL
change in this track.

### 2. Protocol coverage (PARKED until goal 1 is done)

Map and pin-test every function (RX, TX, handshakes, both directions) of
each protocol through the compiler, RTL and gate level. Hardware changes
only when the compiler census shows a refusal no composition can avoid.
Open: I3C ENTDAA fails after five bytes (a compiler/fabric-control issue,
not a reason for I3C-specific RTL).

### 3. Physical locality (PARKED until goal 1 is done)

Make PEs sit where the logical grid says. Placement fences on the current
netlist failed every way they were tried: uniform fences overfill cell 6
(189%), soft regions cost 74,431 GRT overflow vs 28, fences through
detailed placement fail DPL-0017. The netlist is not region-shaped yet, so
the work is structural, in this order:

1. Configuration as a tile-to-tile chain with a register at each tile edge
   (no broadcast `cfg_*` bus; `cfg_rn` has 2,092 loads today).
2. Host read-back (`seen`, `host_byte`, receive registers, `param_*`) as a
   registered ring or per-column bus.
3. Word-network endpoint choice limited to cells near the word port, or
   pipelined; io cells beside their pads.
4. Equal-area slots: the word network out of cell 6 into its own block at
   the SRAM edge; pair small tiles with large (io 6-7k um2 + timer 18k).
5. Keep tile hierarchy through synthesis, then hard macros per tile type
   with edge pins ([HARD_MACROS.md](HARD_MACROS.md)), placed as an abutted
   grid.

The earlier backlog (the anneal0 cell arrangement, hardware candidates
justified by the census, compiler clean-up, the KV260 FPGA port) is in
`git show af68749:NEXT_STEPS.md`; it feeds goals 2 and 3 when they start.

## Archive

Codex's 2026-12-02..04 branches, run notes (`docs/FABRIC_CONVERGENCE.md`,
`docs/next_Steps.md`) and experiment records are kept under
`refs/archive/*` on origin and `archive/*` tags locally, e.g.
`git fetch origin 'refs/archive/*:refs/archive/*'`. Large run artifacts
are in `/scratch/wzhang20/eda/archive_codex_worktree_20261204`.

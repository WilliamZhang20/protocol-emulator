# Next steps and status (2026-12-02)

**Goal:** a Tiny Tapeout chip (IHP SG13CMOS5L) that runs serial protocols it
was never built for: a 3 x 5 actor fabric (stateful dataflow PEs, static
routing, state held in the PEs) that a general compiler targets from `.spt`
source. Done means every mapped protocol function (TX, RX, handshakes, both
directions) passes at the pins in RTL and at gate level, held-out protocols
compile without compiler or hardware edits, and the layout signs off at every
corner.

Earlier plans (lane controller, 5 x 3 grid, clusters) are withdrawn; they
are in git history (`git show bdd424d:NEXT_STEPS.md`).

## Where we are

- **RTL main line:** `experiment/windows-edge`, HEAD `bdd424d`.
  - 15 cells (A3H kinds): shifters 0, 5, 7; logic 1, 3, 12; io 2, 9;
    timer/counters 4, 8, 10, 11, 13, 14; CRC + word port 6.
  - Eight overlapping 2 x 2 window switches, a word network, two SRAM banks
    at the die's left and right edges.
  - Each cell is one self-contained tile module (`src/tile_*.v`), the
    boundary for hard macros ([HARD_MACROS.md](HARD_MACROS.md)).
- **Compiler:** sibling `protocol-emulator-compiler`, branch
  `work/circt-frontend-window` (CIRCT frontend replacing the Rust logical
  IR, in progress there). Study data: `experiments/arch_study/`
  (`ARCH_POLISH.md`).
- **CI on `bdd424d`** (run 46838147219): gds, precheck, gl_test and viewer
  pass. No setup or hold violations at any corner. Open: max-slew warnings
  and 2 antenna nets. The `checks` workflow fails (see below).
- **Verification:**
  - `make verify`, `make formal`; chip regression 31/31.
  - `tools/equiv/chip_sec.sh REV`: whole-chip sequential equivalence
    against a git revision. Use it for every refactor meant to preserve
    behaviour; always plant a mutant as a control.
  - Local LibreLane replay on Slurm (CPU nodes) and `tools/sta` reproduce CI
    signoff.

## Next

1. **Fix `checks`:** `stream-test` fails with "Cannot write
   build/verilator/stream/..." because nothing creates `build/verilator`.
   Add `mkdir -p $(BUILD_DIR)/verilator` to the target.
2. **Cell arrangement for locality.** The placer sorts cells by kind
   (shifters along the bottom, timers right), so the busiest links
   (shifter-timer, io-shifter, io-timer) run 860-1,230 µm.
   - Annealing found **anneal0**, mirrored left-right (pins top-left):
     `io tc tc tc tc / sh sh crc lg lg / tc io sh tc lg`. It maps 239/239
     programs at 1.39 grid steps per link (A3H 2.09), and 215 programs fit
     in one window (A3H 12).
   - On its own it does not help: the flat flow (B0) re-sorted by kind and
     slow setup got worse (-1.056 vs -0.613 ns); region fences failed in
     routing. It pays off only with hard macros (step 3).
   - Before freezing: confirm the compiler's `unknown signal open` fix on
     the new frontend, redraw the held-out sample, and re-run the search,
     including 4 shifters / 5 timers (three timers are almost unused on
     anneal0, and the shifter is the only kind that runs out: 197 of 1,000
     held-out combos need 4-5).
   - Then apply the winner in `kind()` and the tile wiring of `src/mesh.v`,
     plus a compiler target, recompiled images and the chip regression.
3. **Hard macros** ([HARD_MACROS.md](HARD_MACROS.md)): step 2 hardens one
   shifter and one logic tile (Metal1-Metal3, pins on the edges), then all
   five tile types, then a 3 x 5 macro floorplan in the chosen arrangement,
   then local replay to signoff and CI.
4. **Signoff clean-up:** the max-slew violations on the two config broadcast
   nets (buffer the broadcast or move to per-tile flops, HARD_MACROS.md) and
   the antenna nets (GRT antenna margin).
5. **Hardware candidates, each justified by the census:**
   - a direct timer-to-shifter wire per partner pair (77% of shifter-timer
     links are partners on anneal0, 27% on A3H);
   - a second stream reader/writer pair, bank-local (MCU-host combinations
     34/69 -> 69/69 at +5.0% stdcells; GDS passed without windows on
     650994b);
   - a second event field per control row (closes
     `protocol_control_two_input`, the only hardware refusal on A3H).
6. **Protocol coverage:** add held-out Qi (WPC) backscatter, HDMI-CEC and SD
   bus mode; an I3C peer test is in progress in the working tree.
7. **Compiler:** delete px8 and the legacy controller path; retire
   `circt/lab` (it tests the pre-mesh fabrics deleted in 038593b).
8. **FPGA port (KV260):** simulation comparison done; the Windows Vivado
   build and board results are pending.

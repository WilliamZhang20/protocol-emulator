# Formal verification

Formal checks complement the cocotb regression; they do not replace it. Each
RTL block has its own directory with a property harness and an `.sby` task
file. Every harness checks the block against an independently written
reference (a model, a scoreboard, or a pin-level contract), never against a
copy of its own logic.

## Running the suite

Install the YosysHQ OSS CAD Suite, then run from the repository root:

```sh
make formal                 # every target, then the mutation check
make -C formal list         # target names
make -C formal shifter_pe
```

Results and counterexample traces are written beneath `build/formal/`.
Harnesses are single-clock: one solver step is one clock cycle, so a depth
of N checks every input sequence of N cycles from reset.

## Targets

| Target | Tasks | Checked behavior |
| --- | --- | --- |
| `sram_wrapper` | BMC, proof, cover | Masked writes and synchronous reads of the SRAM wrapper against a tracked-address abstraction of the macro. |
| `shifter_pe` | BMC (24 cycles), cover | `out` equals an independently built frame (pre/data in both bit orders/parity/post, lead mode), including gapless restarts and burst mode (words chained with no inner framing, end latch, FIFO underrun, eop-tagged end) and injected parity errors, and the abort line (the frame in progress is dropped with no word pulse or push); with the input looped back, a fully sampled frame reproduces the word in `rx_data` and in every RX push; FIFO requests hold until granted; overrun is flagged; RX pushes are tagged eop exactly at the end of a burst frame and, with the frame fully sampled in loopback, err exactly when its parity was injected. |
| `shifter_pe` (coder) | BMC (30 cycles), cover | Bit coder, sending: the harness counts the bits on the line itself (no access to the tile's run counter); for any stuff length 1-7, either run kind, word length, bit order, FIFO data and timing, and a 0-3 bit CRC tail, no run is longer than N, across burst words, back-to-back frames and the tail. |
| `shifter_pe` (manch) | BMC (30 cycles), cover | Bit coder, Manchester sending: counting ticks from the start from idle (no access to the tile's half-bit state), every odd tick is mid-bit and flips the line, for any word length, bit order, idle level, FIFO data and timing, 0-3 bit CRC tail and stuffing, across burst words and back-to-back frames. |
| `crc_pe` | BMC, proof, cover | The 32-bit configuration against the mirror-image reflected LFSR used by software on every absorb and emit (each with or without its gate level), init, output bit, linked-tail lookahead bit and (registered) residue match. |
| `word_network` | proof, cover | Full and slim modes: route legality against independently stated reach masks and stable writer/TX output beats while stalled, under static-per-run configuration and compliant ready/valid source assumptions. Cover traces exercise both output handshakes in each mode. |

Unbounded proofs use `abc pdr` or, for the word network, SMT k-induction.
PDR did not converge on the shifter
within 30 minutes, nor did k-induction (its reference model counts
differently from the RTL, and without hierarchical references a harness
cannot state the linking invariant), so it is bounded.

Each target also has cover statements so over-constrained harnesses are
visible: a pulled three-word burst framed by start and stop bits, SRAM
readback, and so on.

The `timer_pe` target (and the `-mutations` jobs) are listed in
`formal/Makefile`; CI runs every target as its own job
(`.github/workflows/formal.yaml`). Its counter-mode proof checks the
timer against `timer_pe/fabric_counter.v`, a reference model that is not
part of the chip.



## Removed

The pre-mesh design (protocol_emulator_core, its byte-code controller,
host_interface, byte_fifo, byte tiles and the old timer/edge/logic cells)
was deleted with its proofs: the whole-core protocol proofs (`protocols/`,
`slurm/`), their targets and mutations, and the manual `formal-legacy`
workflow. They are in the history (e.g. commit 3bfb547). The lane controller,
lane core and standalone counter proofs went with the non-chip RTL
(tag archive/pre-rtl-cleanup).

## Mutation check

`make formal` runs `mutation_check.py` last. It builds temporary RTL
variants with one representative defect each and requires the focused BMC
target to reject every one (the repository RTL is never modified):

| Target | Mutations |
| --- | --- |
| `shifter_pe` | RX bit order; burst end latch forgotten; pre bits repeated between burst words; RX eop tag lost; bit coder stuffs one bit late; stuffing run restarts at every word; Manchester mid-bit tick not flipping the line |
| `crc_pe` | feedback ignoring data; absorb gate ignored |

CI runs it as the `mutation-check` job of `formal.yaml`. Seven older
mutations were dropped on 2026-11-30 because their anchor text no longer
exists in the RTL (it only ran in the manual legacy workflow, so they had
drifted): shifter TX bit order, parity polarity, overrun lost, injected
parity error ignored, abort ignored, Manchester advancing every tick, and
the CRC tail lookahead. The shifter and CRC keep their own mutation jobs
(`shifter_pe-mutations`, `crc_pe-mutations`).

## Adding a block

1. Create `formal/<block>/<block>.sby` and a property harness with a
   `clk` input.
2. Write the reference independently of the RTL, and keep environment
   assumptions separate from design assertions.
3. Add cover statements so over-constrained proofs are visible.
4. Add the directory name and its tasks to `formal/Makefile`, and at least
   one mutation to `mutation_check.py`.
5. Run bounded checks before adding an unbounded proof task.

The foundry SRAM is replaced only during formal runs by the sound
tracked-address abstraction. Physical views and timing are validated by
the ASIC flow, while cocotb and the standalone Verilator test compile and
exercise the delivered behavioral model.

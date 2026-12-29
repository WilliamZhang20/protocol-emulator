# Dynamic verification

## Chip regression (cocotb)

`cocotb_tests/test_chip.py` exercises compiled programs from
`architecture/verification/vectors/` at the chip pins. It writes the
configuration and PE parameters over the host interface, runs each program
against a device model in `peers/`, and checks its source tests.
The runner checks plans and cycle assertions.

```sh
make sim                               # from the repository root
python3 tools/precommit_sim.py --jobs 16   # one Verilator process per program
make -C test GATES=yes                 # gate level, on test/gate_level_netlist.v
```

**Gate-level rule:** tests use the top-level pins only (`ui_in`, `uio_*`,
`uo_out`); nothing below `dut.user_project`. See `AGENTS.md`.

## PE execution

Run `make pe-branches` for a cycle scoreboard on the generated timer and
serial PE ports. Use `PE_SEED=49243` to replay a different random sequence.
Each legal opcode visits every source row, destination and outcome, including
self-loops. The 448 combinations run with lengths 1, 16 and a random length.
The driver varies event assignments, unrelated inputs, stalls and tags.
Serial cases check the basic unencoded frame format.

The separate cocotb `branch_scoreboard` checks all eight predicate selectors
at the chip pins. It counts a transition only after the successor emits its
tag. The RTL coverage gate requires every execution branch point to fire.

The [reset isolation test](cocotb_tests/test_reset.py) stops the clock while
the host or mesh owns the pads. It pulses reset and deselect independently,
checks all output buses before the next edge and verifies that the old image
cannot restart. Run it on RTL or gates with `COCOTB_TEST_FILTER=reset_isolation`.

## Whole-chip coverage

Use the same OSS CAD Suite release as the [coverage job](../.github/workflows/test.yaml)
(`2026-07-29`, Verilator 5.051). The coverage floors depend on this version's
branch and toggle instrumentation. After changing simulators, rebuild the
instrumented model in `test/sim_build/rtl_grid12_coverage` from scratch.

Run `make -j2 rtl-coverage` from the repository root. The instrumented
Verilator build replays all 14 survey programs, configuration interlocks,
refill, pads, both host formats and selected simultaneous DMA, logic,
serial and CRC workloads. Long link sessions remain in the normal regression.

* `build/coverage/summary.md` gives hit counts by subsystem. The
  [gate](../tools/rtl_coverage.py) checks separate line, branch, expression
  and toggle floors for each group and the chip. Every manifest file must
  contribute. Vendor models and testbench sources are excluded.
* `misses.tsv` lists untouched points with file, line, expression and scope.
  `merged.dat` and `rtl.info` support further inspection. Run
  `make rtl-coverage-report` to repeat the merge and checks.
* A hit means at least one execution of a simulator point. Verilator can
  combine identical instances. Constants and parameter-only branches remain
  in the denominator. PEak lowers much of the datapath to combinational
  expressions, so line coverage alone says little about operand selection.

Each full host suite also records [scenarios](cocotb_tests/scenario_coverage.py)
after all comparisons, peer checks and invariants for a case pass. Each suite
must independently cover its required stream ports, packet outcomes and host
delays. These counts describe operations in passing tests. A write alone
does not establish that a receiver consumed the data.

The [SRAM scoreboard](cocotb_tests/test_sram.py) writes and reads every
address in each host mode, including increments across bank and page edges.
Its DMA test boots a blank configuration, then checks both reader and writer
descriptors on both banks. With the endpoints disabled, valid descriptors
must stall and invalid ranges must finish without committing any writes.
The [PE scoreboards](cocotb_tests/test_phase.py) check all 16 row and
data-source combinations against four pin patterns, check retirement tags
and compare output selection at all four logic sites. Masked host writes
must preserve unselected bits and the other three sites. These tests also
run on flattened gates.

## Instruction refill

`make refill-cocotb` runs four pin-only tests in
[`test_refill.py`](cocotb_tests/test_refill.py) and checks 142 required outcomes.
The same tests run on flattened gates. CI publishes the hit counts in
the job summary and saves the JSON reports with each host suite.

| Functional coverage | Required outcomes |
|---|---:|
| Eight sites × source half × source row × destination row | 64 |
| Eight sites × four observed tags | 32 |
| Eight sites × two SRAM formats × first and last slots | 32 |
| Two banks × payload reads and writes during playback | 4 |
| Two banks × five invalid ranges followed by recovery | 10 |

Each branch counts only after the next instruction retires. The
[coverage checker](cocotb_tests/refill_coverage.py) fails on missing reports,
empty bins or unexpected bin keys. These results describe the refill
interface. They do not measure whole-chip RTL line or toggle coverage.
`make temporal-coverage` separately replays the protocol survey fixtures.

`bash test/stream/run.sh` replays fixed compiler outputs in a separate C++
Verilator harness. The compiler checkout owns fresh compilation and runs
that harness via `backend/grid12/test-stream.sh`. PEak model checks and
symbolic proofs live under `architecture/verification/`.

## Unit tests

- `make temporal-memory-test` checks the two production memory islands.
- `sram_wrapper_tb.sv`: the foundry SRAM model through sram_wrapper,
  including masked writes (`make memory-test`).

`models/` holds the vendor SRAM simulation models; neither is synthesized.

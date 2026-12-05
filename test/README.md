# Dynamic verification

## Chip regression (cocotb)

`cocotb_tests/test_chip.py` runs every compiled program of the chip's
contract (`experiments/grid_fabric/reorg/compiled/*.mesh_3x5_A3H_win.*`,
produced by protocol-emulator-compiler) at the chip's pins: it writes the
program's configuration and PE parameters over the host interface, runs
it against a model of the device on the other end (`peers/`), and checks
the program's own source tests. `test_mesh_compiled.py` holds the program
runner and `test_compiled.py` the shared failure and invariant helpers.

```sh
make sim                               # from the repository root
python3 tools/precommit_sim.py --jobs 16   # one Verilator process per program
make -C test GATES=yes                 # gate level, on test/gate_level_netlist.v
```

**Gate-level rule:** tests use the top-level pins only (`ui_in`, `uio_*`,
`uo_out`); nothing below `dut.user_project`. See `AGENTS.md`.

## Unit tests

- `stream/`: the SRAM stream reader, writer and bank arbitration, with
  assertions and a mutation that must be caught (`make stream-test`).
- `sram_wrapper_tb.sv`: the foundry SRAM model through sram_wrapper,
  including masked writes (`make memory-test`).

`models/` holds the vendor SRAM simulation models; neither is synthesized.

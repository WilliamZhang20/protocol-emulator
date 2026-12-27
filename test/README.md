# Dynamic verification

## Chip regression (cocotb)

`cocotb_tests/test_chip.py` exercises compiled programs from
`architecture/grid12/fixtures/` at the chip pins. It writes the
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

## Unit tests

- `make temporal-memory-test` checks the two production memory islands.
- `sram_wrapper_tb.sv`: the foundry SRAM model through sram_wrapper,
  including masked writes (`make memory-test`).

`models/` holds the vendor SRAM simulation models; neither is synthesized.

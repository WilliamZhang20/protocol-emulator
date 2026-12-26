# Dynamic verification

## Chip regression (cocotb)

`cocotb_tests/test_chip.py` exercises compiled programs from
`experiments/grid_fabric/reorg/grid15/` at the chip pins. It writes the
configuration and PE parameters over the host interface, runs each program
against a device model in `peers/`, and checks its source tests.
`test_mesh_compiled.py` is the direct mesh entry point used by compiler tests.
Both use `runner.py` for host plans and `invariants.py` for cycle assertions.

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

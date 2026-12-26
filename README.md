![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg) ![](../../workflows/fpga/badge.svg)

# Spatial Protocol Emulator

This Tiny Tapeout chip (IHP SG13CMOS5L) runs serial protocols from a
compiled configuration. The host loads the array and accesses two 1 KiB
SRAM banks through the chip pins.

## GRID12 spatiotemporal branch

The [GRID12 implementation and programming guide](architecture/temporal/README.md)
covers the 3×4 array, PEak controller, local program format, compiler and
physical flow. Four logic, three timer, three serial and two flexible PEs
share 12 switch boxes. Pin events use fixed routes. Stream traffic uses
two memory islands with ready/valid byte transfers.

Run `make temporal-check temporal-synth-check`, then `make temporal-regression`
for both host formats. Use `make temporal-full` for the long Ethernet cases
and `make temporal-i3c SPATIAL=/path/to/spatial` for fractional clocks.
GRID12 needs its own compiled images and placement profile.

## GRID15 reference

[docs/info.md](docs/info.md) describes the reference chip.

The default [GRID15](docs/GRID15.md) build uses one switch per PE, paired LUTs and two 1 KiB SRAMs at the die edges. Placement guides put the CRC registers above the SRAMs and memory control above the grid. Use the checked-in `experiments/grid_fabric/reorg/grid15` images for this routing format.

## RTL (`src/`)

[All five PE families](architecture/README.md) and the five-client SRAM scheduler use PEak, Magma and CIRCT.
Edit their sources under `architecture/`, then run `make aha-rtl aha-check`.
Normal builds use the checked-in Verilog. The timer generates its datapath
and sequential state through CIRCT. Logic, edge I/O, CRC and shifter PEs
combine generated datapaths with Verilog control templates.

| File | Role |
|---|---|
| `project.v` | chip top (`tt_um_protocol_emulator`) |
| `host_interface.v` | host commands on the TT pins, control registers |
| `config_store.v`, `config_latch.v` | configuration store, one latch per used bit |
| `mesh_soc.v` | the mesh, SRAM streams and packet queue |
| `mesh.v` | 15 PEs, 15 switches, word-network wiring |
| `io_pe.v`, `timer_pe.v`, `shifter_pe.v`, `crc_pe.v`, `crc_aux.v`, `logic_pe.v` | the PEs |
| `config_bank.v` | a PE configuration register |
| `word_network.v` | 16-bit stream switch and word stages |
| `stream_reader.v`, `stream_writer.v`, `page_rx.v` | SRAM stream engines |
| `stream_memory.v`, `stream_bank.v` | two SRAM banks, round-robin per bank |
| `sram_wrapper.v`, `sram_pin_*.v` | the SRAM macro with its pin flops, delay chains and buffers |

## Local verification

Python dependencies live in `.venv`; the RTL and formal tools come from the
YosysHQ OSS CAD Suite in `.tools/oss-cad-suite` or `PATH`.

```sh
uv venv --python 3.12
uv pip install --python .venv/bin/python -r test/requirements.txt pytest
export PATH="$PWD/.tools/oss-cad-suite/bin:$PWD/.venv/bin:$PATH"
make verify      # lint, synthesis checks, unit tests, chip regression
make formal      # SymbiYosys proofs of the PEs and the SRAM wrapper
make help        # every target
```

`make precommit` (lint and the chip regression) is the pre-commit hook;
`make install-hooks` enables it. See [test/README.md](test/README.md) and
[formal/README.md](formal/README.md).

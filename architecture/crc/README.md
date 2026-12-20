# CRC and checksum PE

Edit the architecture here. The chip, simulation and formal flows all read
the same generated `src/crc_pe.v`. The old implementation lives in
`formal/crc_pe/original.v.ref` and is only read for equivalence.

* `datapath.py` defines a PEak family for a serial update. It handles
  polynomial feedback, masked shifts, one's and two's complement addition,
  carry folding, linked tail prediction and the priority of simultaneous
  events. The low 32 result bits are the next register value, followed by
  the folded current sum, next carry and predicted bit before inversion.
* `generate.py` assigns addresses to the six configuration fields across
  eight 16-bit writes, including the same-cycle shape bypass.
* `control.v.in` keeps the sequential state, input routing and output
  registers. A shape write affects the registered output on that edge.
  The linked tail uses the current shape. The residue comparison lags by
  one clock.

Use the [shared Python 3.9 environment](../shifter/README.md#regeneration).
Run `make crc-rtl` after a change and `make crc-check` to test the Python
model, compare generated files and prove equivalence. The integer model
checks 64 combinations per width from 1 through 32 with seeded data.
`make crc-equiv` only needs Yosys. The independent protocol properties and
negative tests run with `make -C formal crc_pe crc_pe-mutations`.

To check all generated PEs, run `make peak-check`. Normal builds never
compile intermediate MLIR or load the reference modules.

The stream checks use the [RevEng check values](https://reveng.sourceforge.io/crc-catalogue/all.htm) for CRC-7/MMC, CRC-8/SMBus and CRC-15/CAN, plus all single-byte parity values at width one. These test the arithmetic independently of protocol framing. See [the tile area comparison](../../experiments/switch_grid/pe_area/CRC.md) for the active width decoder and the restricted alternatives.

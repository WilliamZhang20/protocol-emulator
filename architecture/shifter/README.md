# Shifter development

The build consumes `src/shifter_pe.v` and `src/tile_shifter.v`. Edit their sources here.

* `tile.v.in` connects the fabric, host and stream ports. Register 4 bit 14
  reserves a stream byte at launch until the shifter stops. This requires
  abort line 3, single-word mode and no end lookahead. Sink 3 drives line 3,
  while sink 2 drives sample line 4.
* `reservation.py` is the PEak decision for launch, retry and consumption.
  Abort wins over stop. An aborted transfer leaves the FIFO head available
  for the next start. No payload copy is needed. Commit and relaunch cannot
  share an edge. Keep bit 14 clear for continuous bursts and cancellation
  that should discard the current byte. Run `make -C formal transactions`
  to prove the handshake and the integrated eight-bit shifter.

* `positions.py` defines the two bit positions with one PEak family. The Python specialization checks all 4,096 combinations of index, preamble length, inclusive last position, direction and advance. Magma lowers the same definition to CIRCT and Verilog.
* `generate.py` defines the six banked configuration registers and emits their declarations and instances.
* `control.v.in` contains the sequential controller, coding logic and host interface. It also defines how the tile encodes selector writes. It is a Verilog template, outside the synthesis file list.

## Regeneration

Use Python 3.9 for the pinned PEak and Magma stack. From the repository root run

```sh
python3.9 -m venv .tools/peak39
.tools/peak39/bin/python -m pip install -r architecture/requirements.txt
make shifter-rtl
make shifter-check
```

Set `PEAK_PYTHON` to use another interpreter. Commit the generated Verilog alongside any source changes. The full regeneration check requires PEak. The formal CI job uses `make shifter-equiv` with Yosys alone. It proves reset, state preservation and outputs against the original single-context tile with arbitrary host writes. The historical reference in `formal/shifter_pe/original.v.ref` is verification input only. The superseded handwritten implementation remains in Git at `8015a51:src/shifter_pe.v`.

The new RX address is the index relative to the first data bit, or the distance back from the last data bit in reverse order. TX uses that address plus a signed unit step only on an advance. Arithmetic wraps modulo 16. The controller derives the inclusive frame end from the active bank and shares line coding across transmit events. There is no extra pipeline stage.

For a fast whole-chip check, run `make cascade-check` with an OSS CAD Suite
build containing the Slang plugin. It selects the cascade fabric, checks for
undriven nets and loops, and verifies that both SRAM macros survive. The
existing `chip-synth-check` still exercises the native Verilog frontend.

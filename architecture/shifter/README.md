# Shifter development

The build consumes one standalone artifact, `src/shifter_pe.v`. Edit these sources here.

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

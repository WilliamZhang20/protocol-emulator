# Reading and running the PEak architecture

## GRID12 hardware blocks

[GRID12](grid12/README.md) uses the `GRID12` build define. The
`grid12/` directory groups the 3×4 variant and its tools. The table follows
the hardware hierarchy. Edit the PEak sources and templates for generated RTL.

| Hardware | Design source | RTL integration |
|---|---|---|
| Chip, host and pads | [Top level](../src/project.v), [host commands](grid12/host/command.py), [stream control](grid12/soc/streams.py), [packet policy](grid12/soc/policy.py) | [GRID12 SoC](../src/temporal_soc.v) |
| Configuration | [Stream loader](grid12/config/README.md), [write staging](grid12/config/stage.py) | [Generated loader](../src/grid12_loader.v) |
| Array and site roles | [Fabric layout](grid12/interconnect/fabric.py), [feedback](grid12/pe/feedback.py), [ports](grid12/interconnect/ports.py) | [Array](../src/temporal_array.v) |
| Logic PE | [Paired LUTs](logic/) | [Logic tile](../src/tile_logic.v) |
| Timer, serial and flexible PEs | [Local control](grid12/pe/control.py), [execution](grid12/pe/execute.py), [datapaths](grid12/pe/datapath.py), [registers](grid12/pe/control.v.in) | [Shared core specialized by ROLE](../src/temporal_pe.v) |
| Event switch | [Switch kernel](grid12/interconnect/switch.py), [wiring](grid12/interconnect/grid.v.in) | [Event mesh](../src/temporal_grid.v) |
| SRAM islands and DMA | [Stream arbiter](../src/stream_bank.v), [transfers](grid12/memory/dma.py), [segments](grid12/memory/segments.py) | [Production memory](../src/temporal_memory.v) |
| Stream checksum | [Shared CRC and framing](grid12/crc/stream.py) | [SoC connections](../src/temporal_soc.v) |
| Experimental row network and edge CRCs | [Controllers and lanes](grid12/memory/model.py), [edge CRC](grid12/crc/edge.py) | [Prototype](grid12/memory/rows.sv) · [diagram](grid12/memory/sram.svg) |

The [compiler](grid12/compiler/mapping.py), [safety checks](grid12/SAFETY.md)
and [placement profile](grid12/placement/profile.py) operate across blocks.
See the [measured anchor locations](grid12/placement/anchors.svg).

## Logic tile

Start with the [paired logic tile](logic/tile.py). Its `paired_tile` definition
implements one rising edge. It reads the current registers and inputs, selects
four visible outputs, and computes the next eight LUT registers and four host
flags. The [instruction layout](logic/isa.py) names the available sources for
each pin. The [LUT function](logic/datapath.py) is shared with the production
generator.

### Try a two-cycle program

Install the [pinned Python 3.9 environment](requirements.txt).
From the repository root run

```sh
.tools/peak39/bin/python - <<'PY'
from architecture.logic.isa import assemble, encode, truth_table
from architecture.logic.tile import cycle

# LUT0 samples input 1 XOR input 2 when input 0 is high.
xor = truth_table(lambda a, b, c, d: a ^ b)
lut = encode(xor, pins=('in1', 'in2', 'in3', 'in0'), enable='in0')
cfg = assemble([lut])
first = cycle(cfg, pins=0b011)
second = cycle(cfg, pins=0, q=first.next_q, h=first.next_h)
assert (first.outputs, first.next_q) == (0, 1)
assert (second.outputs, second.next_q) == (1, 1)
PY
```

The first edge stores a one. The second cycle exposes it and holds the
register because input 0 is low. The LUT address is A + 2B + 4C + 8D.
LUT k rotates the six data inputs and four host flags by k. Register feedback,
inputs 6 and 7, and enable selectors do not rotate. Tile bit 248 selects
inputs 6 and 7 in place of 4 and 5 for enable codes 5 and 6. Output j uses
Q[j+4] if bit 240+j is set, otherwise Q[(j+1) mod 4] if bit 244+j is set,
otherwise Q[j].

### How one definition is used

| Interpretation | Entry point | What it checks or produces |
|---|---|---|
| Python | [cycle](logic/tile.py) | Execute concrete instructions and inspect state |
| Symbolic | [tile and rtl](logic/prove.py) | Prove every binary configuration, input and state against the production tile |
| Hardware | [lower](peak_lower.py) | Derive circuit ports from the PEak signature and emit Verilog through Magma/CIRCT |

The proof also lowers the full paired transition into a temporary circuit and
compares its outputs with both other interpretations. Production retains the
[existing register wrapper](logic/control.v.in) and generated LUT submodule,
so the checked-in synthesis input stays stable. The same separation between
a PEak calculation and its surrounding RTL applies to several other units.
This follows [Stanford AHA’s description of PEak](https://aha.stanford.edu/research/cgra-architecture-and-tools).

## Build and verify

Run `make peak-rtl` to regenerate the chip and `make temporal-check` to check it.
Run `make temporal-regression` for both host formats.

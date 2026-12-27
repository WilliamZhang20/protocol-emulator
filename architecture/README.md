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

## GRID15 reference chip and fabric

[The layout](fabric.py) lists the physical rows from west to east. Each label
combines a tile type with its stable host cell number. The two CRC engines
attach to switches 7 and 3. The main engine also reads the northbound bundle
from switch 11. The shifter at host cell 6 owns the word port.

[Chip composition](chip.py) connects the host, configuration store and fabric.
A bare port name uses the signal of the same name. For example,
`cfg_addr=mem_addr` connects the fabric configuration address to the shared
memory bus. [The switch template](grid15.v.in) preserves the named buffers
and configuration hierarchy used by physical design.

[The PEak network](grid/network.py) evaluates all 152 tracks in four passes.
Inputs are local taps by cell, three word events, injection values by physical
site, switch bytes 1026–1104, and the first four bytes of each host cell.
The result has 14 lane slots per site, with absent lanes tied low.
[Pad arbitration](io/pads.py) models host ownership and open-drain release.

```sh
make chip-check
# Also check or regenerate the standalone native mapper snapshot
make chip-check COMPILER_DIR=../protocol-emulator-compiler
make chip-rtl COMPILER_DIR=../protocol-emulator-compiler
```

The check lowers both PEak models through Magma and CIRCT. Yosys compares
them to the pad equations and switch loop extracted from production RTL.
The proof treats configuration storage and producer outputs as inputs.
Pin-level cocotb tests exercise programming, sequential behavior and peers.
The host controller, SRAM wrappers, DMA sequencing and physical cells remain RTL.

## Logic tile

Start with the [paired logic tile](logic/tile.py). Its `paired_tile` definition
implements one rising edge. It reads the current registers and inputs, selects
four visible outputs, and computes the next eight LUT registers and four host
flags. The [instruction layout](logic/isa.py) names the available sources for
each pin. The [LUT function](logic/datapath.py) is shared with the production
generator.

### Try a two-cycle program

Install the [pinned Python 3.9 environment](shifter/README.md#regeneration).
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

From the repository root use `make aha-rtl` to regenerate all five PE files and the SRAM bank and `make aha-check` to validate the models, check the generated sources and run the equivalence tests. The build reads the generated files in `src`. Reference Verilog under `formal` is used only for comparison.

| Family | Instances | PEak calculation | Additional implementation |
|---|---|---|---|
| [Timer](timer/README.md) | 3, 4, 5, 8, 11, 12, 14 | Event decoder | Python transition and CIRCT registers |
| [Shifter](shifter/README.md) | 6, 7, 9, 10, 13 | Serial bit positions | Register generator and sequential Verilog template |
| [CRC](crc/README.md) | Switch 7 (main), 3 (auxiliary) | Serial checksum, CRC and lookahead | Register generator and control template for main, separate RTL for auxiliary |
| [Logic](logic/tile.py) | 0, 1, 2 | Complete paired tile transition and LUT30 function | Production wrapper checked against the full model |
| [Edge I/O](io/datapath.py) | Three edge units | Event selection, transition and qualifier | Synchronizers and output registers in the template |

The dual-CRC32 mesh enables [paired LUTs](../docs/GRID15_LOGIC_OPTIONS.md)
in the generated logic wrapper. The base mesh retains the original pin order.

The hardware profile uses LUT_CASCADE. The [compatibility template](logic/compatibility.v.in) preserves the alternate simulation images tested in CI. The tapeout selects only the LUT30 implementation. The PEak models share a [balanced selector](peak_mux.py). Bit zero of the selector chooses within adjacent pairs. Keep the input numbering consistent with the firmware encoder.

Use `make logic-check io-check` to test these two families alone. The Python tests cover 8,192 combinations of LUT selectors and 16,384 combinations of event fields and samples. `make logic-equiv io-equiv` uses Yosys alone to compare the synthesized transitions with the frozen pre-migration versions. These checks cover defined binary inputs. The I/O synchronizer stays in the clocked wrapper. The digital model cannot verify metastability.

The [GRID15 track selector](grid/datapath.py) is also generated from PEak. The project does not require a Lake or Canal installation. The compatibility names `make peak-rtl` and `make peak-check` call the same component targets. Original PE and bank implementations are stored as `formal/*/original.v.ref` outside every chip source list.

## DMA scheduling

[The bank scheduler model](dma/arbiter.py) expresses the five-client arbitration policy as two passes in priority order. `make dma-check` tests the interpreter across all 4,096 request, priority, enable and reset combinations. Both SRAM banks instantiate the generated Magma/CIRCT scheduler in `src/stream_bank.v`. Other client counts retain parameterized arbitration for simulation. `make dma-equiv` compares the three- and five-client banks with the frozen RTL, including grants, read timing and SRAM input pins. The proof supplies both sides with identical arbitrary memory responses.

`make stream-state-check` proves the ring pointer and packet endpoint identities by induction using the production state transitions. The packet proof cuts the input at the writer handshake and memory grant. The full SRAM and multi-client behavior are exercised by `make stream-test`. See [the physical experiments](../experiments/switch_grid/dma_placement/COMPRESSION.md) for the placement and queue-depth tradeoffs.

## Symbolic PEak checks

Run `make peak-prove` with the pinned PEak environment and Yosys. This also
runs under `make aha-check`. Z3 checks GRID15 selection, DMA priority and wrap,
edge qualifiers, timer event decisions, shifter addresses and the CRC/additive
step against arithmetic specifications, including all 32 widths and arbitrary
polynomials. For paired logic, Yosys exports the production RTL transition
relation. The proof compares visible outputs and the next Q and host registers
with the PEak-based model for arbitrary binary inputs, configuration and state.
Four deliberately corrupted configurations must produce counterexamples.

To include the production compiler, rebuild its native backend and run the
following from the ASIC root with the compiler in the adjacent checkout.

```sh
tmp=$(mktemp -d)
python3 ../protocol-emulator-compiler/experiments/arch_study/grid15_census.py \
  "$tmp/census.json" --proof-dir "$tmp/images"
make peak-prove PROOF_IMAGES="$tmp/images/*.hex"
```

Each successful build provides a final hex image and a matching proof JSON.
The checker verifies sink permutations for every tile and proves each distinct
configuration and binding against the pre-packing LUTs or CIRCT controller
table. Wide Q6 and Q7 are unconstrained scratch registers. A private feedback
mirror must preserve equality with its public source and replace an unobserved
register. This checks packing after lowering. It assumes the incoming logic
specifications and pre-pack routing are correct. Unmapped workloads have no
image and remain listed in the census.

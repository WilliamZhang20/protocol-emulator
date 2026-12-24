# Building the PEak components

All five PE families in the switch grid use PEak with a Python model and a Magma/CIRCT hardware implementation. Install the [pinned Python 3.9 environment](shifter/README.md#regeneration) once. From the repository root use `make aha-rtl` to regenerate all five PE files and the SRAM bank and `make aha-check` to validate the models, check the generated sources and run the equivalence tests. The build reads the generated files in `src`. Reference Verilog under `formal` is used only for comparison.

| Family | Instances | PEak calculation | Additional implementation |
|---|---|---|---|
| [Timer](timer/README.md) | 3, 4, 5, 8, 11, 12, 14 | Event decoder | Python transition and CIRCT registers |
| [Shifter](shifter/README.md) | 6, 7, 9, 10, 13 | Serial bit positions | Register generator and sequential Verilog template |
| [CRC](crc/README.md) | Switch 7 (main), 3 (auxiliary) | Serial checksum, CRC and lookahead | Register generator and control template for main, separate RTL for auxiliary |
| [Logic](logic/datapath.py) | 0, 1, 2 | LUT30 pin muxes, truth table and enable | Host flags, cascade selection and registers in the template |
| [Edge I/O](io/datapath.py) | Three edge units | Event selection, transition and qualifier | Synchronizers and output registers in the template |

The dual-CRC32 mesh enables [paired LUTs](../docs/GRID15_LOGIC_OPTIONS.md)
in the generated logic wrapper. The base mesh retains the original pin order.

The hardware profile uses LUT_CASCADE. The [compatibility template](logic/compatibility.v.in) preserves the alternate simulation images tested in CI. The tapeout selects only the LUT30 implementation. The PEak models share a [balanced selector](peak_mux.py). Bit zero of the selector chooses within adjacent pairs. Keep the input numbering consistent with the firmware encoder.

Use `make logic-check io-check` to test these two families alone. The Python tests cover 8,192 combinations of LUT selectors and 16,384 combinations of event fields and samples. `make logic-equiv io-equiv` uses Yosys alone to compare the synthesized transitions with the frozen pre-migration versions. These checks cover defined binary inputs. The I/O synchronizer stays in the clocked wrapper. The digital model cannot verify metastability.

The host, DMA readers and writers, switch fabric, SRAM wrappers and physical integration remain separate RTL. The project does not require a Lake or Canal installation. The compatibility names `make peak-rtl` and `make peak-check` call the same component targets. Original PE and bank implementations are stored as `formal/*/original.v.ref` outside every chip source list.

## DMA scheduling

[The bank scheduler model](dma/arbiter.py) expresses the five-client arbitration policy as two passes in priority order. `make dma-check` tests the interpreter across all 4,096 request, priority, enable and reset combinations. Both SRAM banks instantiate the generated Magma/CIRCT scheduler in `src/stream_bank.v`. Other client counts retain parameterized arbitration for simulation. `make dma-equiv` compares the three- and five-client banks with the frozen RTL, including grants, read timing and SRAM input pins. The proof supplies both sides with identical arbitrary memory responses.

`make stream-state-check` proves the ring pointer and packet endpoint identities by induction using the production state transitions. The packet proof cuts the input at the writer handshake and memory grant. The full SRAM and multi-client behavior are exercised by `make stream-test`. See [the physical experiments](../experiments/switch_grid/dma_placement/COMPRESSION.md) for the placement and queue-depth tradeoffs.

## Symbolic PEak checks

Run `make peak-prove` with the pinned PEak environment and Yosys. This also
runs under `make aha-check`. Z3 checks the shifter addresses and CRC/additive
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

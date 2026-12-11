# Configuration bus: specification and migration (draft, 2026-12-08)

## Where the configuration lives today

The host writes the configuration vector a byte at a time (11-bit byte
address, 8-bit data). Every bit is a reset latch (`sg13cmos5l_dlhrq_1`,
about 31 µm²) that stays readable all the time, like an FPGA's
configuration cells. There is no SRAM macro involved. An SRAM macro cannot
do this job: it outputs one word per clock, and a multiplexer select must
be valid on every clock.

| Block | Bytes | Latches (5ea169b netlist) | Where the latches sit |
|---|---|---|---|
| PE cell c | [64c, 64c+64) | logic 361, timer 74-77, CRC 39, shifter 30-36 | in the tile (`cell_config.v`) |
| Switch selectors (switch grid) | inside [960, 1106) | about 640 used | **central**, in `config_store` |
| Word network | inside [960, 1106) | 117 bits | **central** |
| Edge io units | inside [960, 1106) | 3 x 76 bits | **central** |

`config_store` is two things:
- **The write path, a staging area:** register, strobe, close, with
  glitch-free latch enables by construction.
- **The home of the top bits:** 852 latches in the 5ea169b netlist.

The first role is the bus. The second is what we move out.

## Why move the top bits out

FPGA configuration cells sit inside the tile, next to the multiplexer they
drive, and are loaded through frame addressing that runs through the array.
Our PE configuration already works this way. The switch selectors do not:
- about 640 select wires run from the central store to switches spread
  across the die;
- 5ea169b's predecessor had 12 max-slew violations on exactly those nets;
- the store (59k µm² incl. decode) is the largest single block, and it
  pulls cells toward it, which limits locality (goal 3).

**Cost.** The same latches, moved: no new cell type, no macro, no extra
power grid. The write bus (`addr_q`, `data_q`, strobe, `latch_rn`) already
reaches every tile.

**IR drop.** Essentially unchanged:
- Configuration latches change only during a configuration write, and the
  mesh is held then. At run time they are static and only leak.
- Moving them does not change the run-time switching current.
- The select wires become short local nets, which helps slew.

## The bus (what exists, made explicit)

Signals, all from `config_store`, already routed to every tile:

| Signal | Width | Meaning |
|---|---|---|
| `cfg_addr` | 11 | staged byte address (registered at clock 0) |
| `cfg_data` | 8 | staged data |
| `cfg_strobe` | 1 | one clk period per write, rises at clock 1; timed as the generated clock `cfg_strobe` (`mesh_chip.sdc`) |
| `cfg_rn` | 1 | latch reset (reset or `clear`) |

**Rules:**
- Every configuration **block** owns a contiguous byte range `[BASE,
  BASE+BYTES)` and a used-bit mask.
- A block's latch for byte b opens on `strobe && addr == BASE + b`, using
  the address decode registered a clock earlier, as now. Bits outside the
  mask are not stored and read 0.
- Blocks are leaves. Nothing reads another block's latches through the
  bus, and there is no readback (today there is none either).

One generic module, `config_block #(BASE, BYTES, MASK)`, replaces both
`cell_config.v`'s latch array and `config_store`'s storage. Each kind keeps
only its parameters.

## Address map

The map is generated from the compiler's routing graph (`fabric_graph/`).
Every selector field there already has a bit offset. The generator emits:
- the RTL parameter table: each block's `BASE`, `BYTES` and `MASK`;
- the compiler's encoder offsets;
- the `tools/sta/edges_sw.json` fields.

Today's map is kept, so compiled images do not change:

| Block | Bytes | Bits used |
|---|---|---|
| cells 0-14 | 64 each from 0 | per kind (`cell_config.v`) |
| word network (and top control bits) | 960 + [0, 16) | 124 |
| (window wires, window fabric only) | 960 + [16, 36) | 160 |
| edge io unit u | 960 + 36 + 10u | 76 |
| switch g | 960 + 66 + 10g | 80 minus the slots that do not exist |

## Migration (each step is behaviour-preserving: same images, same tests)

1. Introduce `config_block` and use it in `cell_config.v`. This is a
   refactor; the PE latches stay where they are.
2. **Switch latches move to the switches.** *Done on exp/switch-grid
   (2026-12-08): `config_block.v`, one per `switch_[g]`; `cfg_top` is 528
   bits again; same images; 78/78 programs pass in simulation.* Each `switch_[g]` generate
   block in `mesh.v` instantiates its own `config_block` (10 bytes), and
   `cfg_top` loses bits [528, 1168). This is the step that pays: short
   select nets, a smaller central block.
3. The word network and edge io units each get their own block, beside the
   logic they configure. `config_store` is then only the write path.
4. Generate the map from `fabric_graph` (above).

**Checks at each step:**
- the 78-program simulation regression;
- the chip synthesis check;
- `tools/sta/edges.sh`, every routing edge still exists;
- per-program STA;
- for step 2, the max-slew count on switch nets.

**Risk to watch:** clock tree synthesis on latch enables. With the store's
generated clock in the placement-and-routing constraints, CTS built a tree
per gated enable and hung (0c5527c). Placement and routing therefore omit
it (`mesh_chip_pnr.sdc`). Step 2 adds 8 enable groups, one per switch, so
this has to be checked on the first GDS run.

### Second DMA channel pair on the switch grid

Word configuration bit 125 opts into the second pair. When set, bits
120:117 select its RX shifter and bits 124:121 select its TX shifter
(15 disconnects an endpoint). These selectors share the compare-capture
field, so the compiler rejects programs that need both features. Legacy
images leave the opt-in bit clear. The second writer stores bytes and
reports its count, while packet descriptors stay on the first writer.

To build the `dma2_rx` and `dma2_tx` fixtures, compile the compiler repo's
`experiments/arch_study/programs/streams_rx2.spt` and `streams_tx2.spt`
against `mesh_3x5_edgeio_d` with its `host.streams2` flag set. Translate
the window images with `experiments/switch_grid/translate.py` and
regenerate the host load sequences with the compiler's
`backend/hardware/load_sequence.py`. The pin-level runner uses both DMA
channels through the ordinary host link.

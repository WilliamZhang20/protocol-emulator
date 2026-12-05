# Hard-macro tiles: a regular 3 x 5 layout

Goal: the 15 PEs sit on the die as a regular 3 x 5 array of hardened tiles,
instead of the placer's free blob. The cell logic stays the same; only the
physical hierarchy changes.

Why fences failed (flat design, four variants): the placer still optimises
each net on its own, then gets forced into boxes that do not match how the
logic connects. Wire length doubled (1.66M -> 3.3-5.2M um) and global routing
failed. A hardened tile fixes the boundary by construction: its pins are on
its edges and only tile-to-tile nets are routed at the top.

## Tile boundary

One tile per cell holds everything that belongs to that cell alone:

- the PE (io_pe, timer_pe, shifter_pe, crc_pe or logic_pe)
- its configuration latches (its slice of config_store), written over a
  broadcast byte bus {we, addr, data}: each tile decodes its own 64 bytes
- its sink multiplexer: the tile takes a 52-bit source bus (its neighbours'
  locals and the window wires entering its windows; unused bits tied 0 at the
  top) and the selectors stay inside the tile
- its sticky `seen` flags, and for shifters the pulse registers, the held
  byte and the one-byte receive register

The top level keeps what is shared: the eight window switches (5-bit 16:1
selects), the word network beside cell 6, the host interface, the stream
engines and both SRAMs, the pad OR, and the word-network and window-wire
configuration (288 latches).

One macro serves every cell of its type, so a tile cannot know its cell
number: the top decodes `param_cell == c` and the config byte range per tile
and passes one-bit selects. Sink selectors are 5 bits wide in the corner
cells (0, 4, 10, 14: 20 entries) and 6 bits elsewhere; the tile takes a
`narrow` strap tied at the top, so the compiler's encoding does not change.

Configuration storage inside a tile: today each bit is a reset latch opened by
`strobe` AND a byte decode, timed as a generated clock (cfg_strobe,
mesh_chip.sdc). Crossing a macro boundary, that second clock would have to be
carried through the macro's timing model. Proposed instead: the tile stores
its bits in enabled flops on clk (write = strobe && byte select), so every
tile is a single-clock block and its liberty model is plain setup/hold to
clk. Cost ~+18 um^2 per bit (dfrbpq 49 + mux vs dlhrq 31): +0.7k for a
shifter, +7k for a logic tile, ~+38k on the chip. The host-visible write
protocol does not change.

Routing budget: the top flow routes up to Metal4 (RT_MAX_LAYER), so tiles
route on Metal1-Metal3 and leave Metal4 over them for the top; the PDN
straps on Metal4/Metal5 have to be planned with that in mind.

Five tile types, 15 instances: shifter x3 (0, 5, 7), logic x3 (1, 3, 12),
io x2 (2, 9), timer x6 (4, 8, 10, 11, 13, 14), crc x1 (6, the word port).

## Sizing (synthesis, IHP sg13cmos5l liberty, 2026-12-01)

| PE | synth um^2 | config latches | tile estimate post-PnR |
|---|---|---|---|
| shifter_pe | 38,559 | 36 | ~54k |
| crc_pe | 23,654 | 3 + 36 | ~33k |
| timer_pe (LIVE=0) | 16,506 | 64 + 36 | ~27k |
| logic_pe | 14,095 | 392 | ~37k |
| io_pe | 2,975 | 52 + 36 | ~10k |

Tile estimate = (PE + latches x 30.84 + sink mux and glue) x 1.235.
Core is 1718.4 x 703.1 um (1,208,173 um^2); the SRAMs (~150 x 330 um each)
sit at the left and right edges. A 5-column array between them leaves
~280 x 234 um (65k um^2) per slot: the shifter at ~83% is the tight one.
Tiles of different types may have different widths per column; the array only
needs aligned rows and columns.

## Steps

1. RTL: tile modules (tile_shifter, tile_timer, tile_io, tile_logic,
   tile_crc) carved out of mesh.v and config_store.v, mesh becomes 15 tile
   instances plus the shared logic. Same behaviour: full regression, formal,
   bounded equivalence against the current mesh.
2. Harden one shifter tile and one logic tile locally (Slurm CPU, LibreLane
   macro flow): real area, pin placement on the edges, low metals only
   (Metal1-Metal3) so the top routes over the tiles. Decide slot sizes.
3. Harden all five tile types; commit LEF/GDS/netlists like the SRAM macro.
4. Top-level floorplan: 3 x 5 array with MACRO placements, the SRAMs at the
   edges, shared logic in the channels; top-level PDN over the tiles.
5. Local LibreLane replay to signoff (DRT 0, STA all corners, antenna),
   then CI.

## Status

- RTL cleanup: done (0293871, da32e3e, caee49a; pushed 2026-12-02).
- Step 1 (2026-12-02): tile_io, tile_timer, tile_shifter, tile_crc,
  tile_logic, with cell_config (the cell's latches, opened by the store's
  staged write) and sink_mux (narrow strap). mesh.v instantiates 15 tiles
  and keeps the window switches, the word network, the CRC link and tx/rx
  selects; config_store keeps the staging and the 288 word-network/wire
  bits. The store's strobe flop is a kept cell (store.strobe_ff) so the
  SDC's generated clock no longer depends on synthesis net names.
  Verified: whole-chip sequential equivalence against 3e2e20a (the last
  pre-cleanup commit) with tools/equiv/chip_sec.sh: ABC dprove
  "equivalent" on 25,436 latches; a planted host-register mutant is "not
  equivalent" (bmc3, frame 9). Lint, chip-synth-check, synth-check,
  gds-config-check; chip regression 31/31 (Slurm CPU node).
  Flat LibreLane flow on the tiled RTL (Slurm): DRC 0, setup met at every
  corner (slow +0.75 ns, was -0.85), hold met; open: 18 max-slew
  violations (two broadcast nets, -0.19 / -0.04 ns at the slow corner) and
  2 antenna nets.
- Next: step 2, harden one shifter tile and one logic tile.

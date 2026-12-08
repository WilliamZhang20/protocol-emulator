# Central hub placement: proposal and mapping risks (draft, 2026-12-08)

## The idea

Put the functions that exist once and that every protocol shares in the
middle of the 3 x 5 grid:
- the CRC PE;
- the word network stages;
- the stream reader and writer.

Put the SRAM banks on the bottom edge directly below them, and the other
PEs around them, the scarce shifters nearest. Data then flows outward from
the centre: a word goes from SRAM to the reader, through the word network,
to a shifter, as serial events to the pins. The return path is the same in
reverse. No route crosses more than half the chip. A protocol pair (RX and
TX, or two directions) can use the two sides symmetrically.

**Why centre, not corner (today: CRC at cell 6, SRAMs in the two bottom
corners):**
- The worst distance from any PE to the one shared function is the
  smallest possible.
- Timing closure depends on the worst hop count, so this bounds it for
  every program.
- The array stays mirror-symmetric, so the compiler can treat left and
  right as equivalent.

## Candidate arrangement (logical grid = physical grid)

```
 row 0:  L   T   S   T   L
 row 1:  T   S   C   S   T        C = CRC (centre, cell 7)
 row 2:  T   L   S   T   T        S = shifter, T = timer, L = logic
            [SRAM][SRAM]          reader/writer + word network under C
```

Kind counts are as today: 3 logic, 7 timers, 4 shifters, 1 CRC. If the
two near-empty timer slots (today's 8 and 11, 5k and 8k µm²) become
shifters, the ring around C can be all shifters.

## Physical side

Measured on the seeded placement repeat (rep1):
- **Store.** The central `config_store` (59k µm²) is the main pull on
  placement. Moving the switch selectors out (CONFIG_BUS.md step 2) is a
  prerequisite. Otherwise the hub competes with the store for the centre.
- **SRAMs.** Each 1024x8 macro is about 150 x 78.5 µm (11.8k µm², less than
  one PE). At the bottom edge under the hub, the reader and writer pin
  flops (already column-placed, `tools/sram_pin_placement.py`) sit right
  under the word network. The macros stay at the core edge, where they do
  not obstruct routing inside the grid.
- **Uniform pitch.** Every tile keeps the same pitch. The hub is a
  difference in *contents*, not geometry, so the per-hop delay table stays
  one number per edge type.

## Mapping challenges and bottlenecks (to check before adopting)

1. **CRC-to-shifter links are east/west only** (`mesh.v` `CRC_E` /
   `CRC_W`). Only the two shifters beside C get a direct CRC link; the
   ones above and below reach CRC only through the word network. Programs
   with two CRC'd streams compete for those two slots, as they do today
   for 6's neighbours. A fix is N/S CRC links, an RTL change.
2. **Shifters are the scarce kind:** 197 of the 1,000 held-out combos need
   4-5. In a hub every shifter sits in the ring, so a 5-shifter program
   still fits only if a ring slot is a shifter: the converted timer slot.
3. **Pin distance.** Edge io units sit at the die edge by the pads, and
   the shifter-to-io link is one of the heaviest in the census. A central
   shifter is further from the pins than a corner one. Pin events are read
   by every sink through the edge io lists, so this costs wire delay, not
   connectivity. It must show up in per-program STA, not be assumed away.
4. **Timer and logic adjacency.** Timer-to-shifter is the other heavy
   link. Timers in the outer ring are adjacent to a shifter, but the logic
   cells in the corners are 2 switch hops from the hub.
5. **The compiler's arrangement study must be re-run.** The census-weighted
   arrangement search (compiler `experiments/arch_study`, arrange.py)
   optimised a different objective (anneal0). The hub has to be scored on
   the same mapper over the 1,000-program corpus: programs mapped, mean
   and worst grid steps, shifter contention.
6. **Word network reach lists** (`word_network.v`) are not all-to-all.
   Centralising shortens their wires but does not change which stages
   reach which, so it relieves no logical bottleneck there.

## Plan

1. Score the arrangement with the compiler mapper on the 1,000-program
   corpus, against today's (arch_study, a new subfolder plus a switch).
2. If it holds, run a placement experiment on exp/goal3-regions:
   - seeds at uniform slots;
   - the hub arrangement;
   - CONFIG_BUS step 2 first.

   Judge it by Spearman, HPWL, GRT overflow, and per-program STA (worst
   slack and spread).
3. Adopt only if worst per-program slack improves and routing does not
   degrade.

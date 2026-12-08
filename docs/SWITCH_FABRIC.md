# Switches at grid intersections, strict 2 x 2: assessment (2026-12-07)

The proposal keeps today's 8 switch positions: the interior intersections of
the 3 x 5 grid, where the 2 x 2 windows are. The changes are:

- a PE connects **only** to the switches at its own corners: corner PEs 1,
  edge PEs 2, PEs 6-8 four. There is no direct path to a neighbour PE;
- switches link to their neighbouring switches.

```
A       A       A       A       A      A = PE, R = switch (8, at the interior
  \   /   \   /   \   /   \   /        intersections). R──R and R│R are
    R ───── R ───── R ───── R          switch-to-switch links (horizontal and
  / │ \   / │ \   / │ \   / │ \        vertical); each A is wired only to the
A   │   A   │   A   │   A   │   A      R's at its corners (the diagonals).
  \ │ /   \ │ /   \ │ /   \ │ /        No PE-to-PE link in any direction.
    R ───── R ───── R ───── R
  /   \   /   \   /   \   /   \
A       A       A       A       A
```

A 24-switch version, with switches on the boundary too, is assessed at the
end for comparison.

## How routing works today (exp/edge-io-c, mesh.v): a 3 x 3 neighbourhood

- Every PE has 4 one-bit outputs ("locals", all registered) and 3-8 one-bit
  inputs ("sinks"); there are 75 sinks.
- The 8 interior intersections are "2 x 2 windows", but a window is not a
  switch a signal passes through. Each sink has one wide selector (6 bits,
  5 in corner cells) over the locals of every cell in every window its cell
  belongs to. **A PE therefore reads its whole 3 x 3 neighbourhood,
  diagonals included, directly**: the sink mux spans up to 9 cells.
- Each window also drives 4 window wires (5 bits each) to the window two
  columns over (col XOR 2), for one hop further. There are no switches on
  the boundary and no switch-to-switch links.
- Edge io pin events are in every sink's list; the edge io pad sinks select
  from all 60 grid locals.

## 8 switches: results

Model (experiments/switch_grid/switch8.py):

- Each switch drives T_h tracks on each horizontal link and T_v on each
  vertical link.
- Turns go X then Y only, with no U-turns, so the track graph is acyclic.
- Each switch has P PE-facing outputs, read only by its own PEs. Their
  inputs are the PEs' locals and every arriving track.
- Sinks read every output of their switches. Edge io events stay direct.

Nets are routed with negotiated congestion at today's placement. Area uses
the same mux model as below (today's fabric = 67k µm²).

| T_h | T_v | P | Routes | Max hops | Routing area | vs today |
|---|---|---|---|---|---|---|
| 1 | 1 | 2 | 74/82 | 4 | 48k | -29% |
| 1 | 1 | 4 | 76/82 | 4 | 59k | -13% |
| 2 | 1 | 3 | 80/82 | 4 | 62k | -8% |
| 2 | 1 | 4 | 80/82 | 4 | 67k | 0% |
| **2** | **2** | **4** | **80/82; 82/82 with usb re-placed** | **4** | **73k** | **+9%** |
| 3 | 2 | 4 | 81/82; 82/82 with usb re-placed | 4 | 82k | +23% |

usb is the one program that does not route at its window-fabric placement:

- 15 nets among cells 0-8 cross the top row.
- Corner logic cell 0 has a single switch.
- At T_h = 2, T_v = 2, P = 4 it routes after a same-kind re-placement of
  its timers and shifters (experiments/switch_grid/usb8.py: trial 22 and 17
  of 150). The 2-1-3 variant does not route it with any of 150.
- The permutation ignores the word-port and shifter-link constraints, so a
  compiler placer has to confirm the result.

The recommended point is **T_h = 2, T_v = 2, P = 4**:

- 28 track muxes plus 32 PE-facing outputs;
- sink muxes of 22-54 inputs, 6 bits, as today;
- +6k µm² of routing, under 1% of the die;
- every program routes with at most 4 track hops, provided placement is
  routing-aware.

## The 24-switch model (switches on the boundary too)

- 24 switches. A switch sees only the locals of the up-to-4 PEs around it.
- Each switch drives directional tracks E/W/N/S to its neighbour switches
  (none off the grid): T_h tracks on each horizontal link, T_v on each
  vertical link.
- Track mux inputs: the surrounding PE locals, the tracks arriving in the
  same direction (straight), and for N/S tracks only, the E/W tracks
  arriving (a turn, X then Y). There are no U-turns.
- A PE sink reads any output track of its four corner switches. As today it
  also reads the edge io pin events and constants. Edge io pad sinks keep
  their own select of any grid local; they belong to the edge block, not the
  PE grid.
- **No combinational loop by construction.** The track graph is acyclic
  (checked: a topological sort covers every track), and PE locals are
  registered.

```
            N out ▲   ▼ N in
   ┌────┐         │   │         ┌────┐
   │ PE ├─locals─►┌───┴───┐◄─locals─┤ PE │      each output track = 1 mux:
   └─▲──┘   W in ►│switch │► E out  └──▲─┘        E/W: locals + straight
     │     W out ◄│ (4x6) │◄ E in      │          N/S: locals + straight + E/W turns
   sinks read     └───┬───┘        sinks read
   the switch's   S in ▲   ▼ S out the switch's
   output tracks                   output tracks
```

A neighbour connection (today one sink mux) is now local -> one track mux at
a shared corner switch -> sink mux. Orthogonal neighbours share 2 switches,
diagonal neighbours 1.

## Viability: routing every compiled program

Method (experiments/switch_grid: decode.py, route2x2.py, routeP.py, turns.py, usb_t1.py):

- Decode each of the 82 compiled rev D programs into nets: one PE local to
  the sinks that read it, with today's placement unchanged.
- Route the nets as trees with negotiated congestion (PathFinder), with
  capacity T per track.

The placement was made for the window fabric, so the test is conservative.

| Variant | Routes | Max hops (programs) | Routing area* | vs today |
|---|---|---|---|---|
| Today (3 x 3 direct + window wires) | 82/82 | 1 extra mux on window wires | 67k | |
| 2 x 2, T = 1 | 80/82 (usb fails) | 5 (1) | 61k | -10% |
| 2 x 2, T = 1 + 1-2 PE-facing outputs per switch | 80/82 | 5 | 72-85k | +7 to +27% |
| 2 x 2, T = 1, west-first turns | 80/82 | 9 (2) | 61k | -10% |
| **2 x 2, T_h = 2, T_v = 1** | **82/82** | **5 (2), 4 (5)** | **82k** | **+23%** |
| 2 x 2, T = 2 | 82/82 | 4 (8) | 102k | +52% |

\* Area comes from a mux model fitted to IHP synthesis: 12.5 µm² per input
plus 30.84 µm² per configuration latch. The model gives 67k for today's
fabric, where synthesis measured 73.4k. +15k µm² is about 2.4% of the
rev D die (642k).

Why usb fails at T = 1:

- 15 nets among cells 0-8 cross the top band westward.
- A row-0 PE reaches only switch rows 0-2, so each vertical cut offers three
  westbound tracks.
- No re-placement fixes this: 300 random same-kind permutations all fail.
  Neither do PE-facing outputs or a freer turn model. One more horizontal
  track does fix it.

Configuration:

- The T_h = 2 / T_v = 1 grid has 116 track muxes (5 bits each, in cfg_top
  where the 160 window-wire bits are now) and sink muxes of 32-38 inputs
  (6 bits each, as today).
- That is 930 routing bits against 590 today.

## Costs and risks

- **Timing.** Every PE-to-PE connection gains at least one track mux
  (about 22:1, roughly 1 ns at the slow corner, estimated), and long routes
  gain up to 5.
  - The slow corner is within 0.5 ns on today's longest configured paths
    (logic -> window -> shifter -> word network).
  - So a 2 x 2 fabric needs either per-program configured STA to reject slow
    routes (tools/sta does this today), or a register on long hops. A
    register changes the event timing the compiler relies on.
- **Compiler.** It needs a switch router. Until then, a translator
  (decode -> route -> encode, the code above) can run today's compiled
  programs on it.
- **Workloads.** The 1,029-program census has no routing-limited failures:
  all 343 are timer or shifter counts. The 2 x 2 grid does not recover
  programs; it changes what the fabric is: regular, local, routable end to
  end, and reach is no longer capped at 3 x 3 plus one hop.

## Recommendation

The 8-switch strict 2 x 2 fabric is viable at T_h = 2, T_v = 2, P = 4:

- every compiled program routes (usb only after re-placement);
- the routing area is +9% (under 1% of the die);
- no combinational loops by construction.

The 24-switch grid needs T_h = 2 to route usb at all and costs +23%; the
boundary switches mostly add reach no program uses.

Next step: implement it as a selectable mesh variant (`ROUTING` parameter,
the window fabric stays the default) with the translator. Then run the
compiled program tests on the translated configurations, and per-program
configured STA, to measure the hop cost rather than estimate it.

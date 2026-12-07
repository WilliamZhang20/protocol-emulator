# Switches at grid intersections: assessment (2026-12-07)

The proposal: a configurable switch R at every grid intersection, each PE (A)
in the space between four switches, PEs attached to their four corner
switches and switches linked to their neighbours, so a signal can be routed
anywhere on the grid.

```
R──────R──────R──────R──────R──────R
│ \  / │ \  / │ \  / │ \  / │ \  / │
│  A   │  A   │  A   │  A   │  A   │      3 x 5 PEs -> 4 x 6 = 24 switches
│ /  \ │ /  \ │ /  \ │ /  \ │ /  \ │
R──────R──────R──────R──────R──────R
```

## How routing works today (exp/edge-io-c, mesh.v)

- Every PE has 4 one-bit outputs ("locals", all registered) and 3-8 one-bit
  inputs ("sinks": logic 8, shifter 6, CRC 6, timer 3; 75 sinks in all).
- The 8 **interior** intersections are "2 x 2 windows". A sink selects, by a
  6-bit selector in its cell's 512 configuration bits (5 bits in corner
  cells), any local of any cell in a window it belongs to (its 3 x 3
  neighbourhood, diagonals included), any window wire entering those
  windows, or an edge io unit's pin events (in every cell's list).
- Each window drives 4 window wires (5 configuration bits each, at
  cfg_top[128 + 5w]) to the window two columns over (col XOR 2). A wire
  carries only a local, never another wire: one hop at most. There are no
  switches on the boundary and no switch-to-switch links.
- Edge io pad sinks select from all 60 grid locals.
- Every local is a register, so no configuration can close a
  combinational loop.

So today's windows are switches at the interior intersections, without the
R──R links that would make the grid routable end to end.

## The proposal as a routing model

Assumptions, inferred from the sketch and the RTL:

- Signals stay 1 bit (locals and sinks are 1 bit).
- 24 switches; a switch is linked to its up-to-4 neighbours by W
  unidirectional tracks each way (W = 1 or 2 compared below), and sees the
  locals of the up-to-4 PEs around it.
- A switch output track is a configured mux. Its inputs are the track
  continuing straight, the up-to-16 surrounding PE locals and, for vertical
  outputs only, the horizontal tracks turning into it (dimension order: X
  then Y). A route therefore turns at most once. Routes can cross (separate
  tracks) and fan out (any number of muxes may select the same input), but
  a track carries one signal.
- A PE sink keeps today's direct choice of neighbour locals and edge events.
  In place of the window wires, it can read the incoming tracks at its 4
  corner switches (4 switches x 4 directions x W).
- **No combinational loop by construction.** Straight tracks only continue
  in their own direction, and turns are X to Y only, so no track path
  returns to where it started. PE outputs stay registered.

One switch with its four PEs (W = 1 shown; each arrow is one track):

```
                 N in   N out
                  │       ▲
        ┌──────┐  ▼       │  ┌──────┐
        │ PE a ├──locals──┐  │ PE b │
        └──────┘          │  └──┬───┘
  W in ──────────►┌───────┴────┐◄─── locals of a, b, c, d (16)
  W out ◄─────────┤   switch   ├────────────► E out   X out: straight + 16 locals
                  │  (config:  │◄──────────── E in    Y out: straight + X turns + 16 locals
        ┌──────┐  │  1 sel per │  ┌──────┐
        │ PE c ├──┤  out track)├──┤ PE d │   sinks of a-d may read every
        └──────┘  └──┬──────▲──┘  └──────┘   track entering this switch
                     ▼      │
                   S out   S in
```

## Viability against the current fabric

Measured on the 82 compiled rev D programs (configurations decoded with a
Python copy of mesh.v's source lists) and the 1,029-program mapping census:

| | Today | Switch grid W = 1 | Switch grid W = 2 |
|---|---|---|---|
| Reach | 3 x 3 neighbourhood + one fixed col XOR 2 hop | any PE to any PE (one turn) | same, two signals per link |
| Routing area (synth, IHP liberty) | 73.4k µm² | 101.2k (+38%) | 139.5k (+90%) |
| Die impact (post-PnR, vs D 642k µm²) | | about +34k (+5%) | about +82k (+13%) |
| Combinational path per route | local -> 16:1 -> 64:1 -> PE | local -> up to 7 hops of 17-22:1 -> 64-128:1 -> PE | same |
| Loops | none (registered locals) | none (dimension order) | none |

Workload demand:

- Of 1,151 decoded connections, 694 are neighbour locals (distance <= 1),
  372 edge pin events and 85 window wires (distance 2-3). 24 of 82 programs
  use a window wire.
- **The census has no routing-limited programs.** All 343 failures of 1,029
  on rev D are resource counts (224 need an 8th timer, 61 a 5th or 6th
  shifter, 58 both). More reach recovers none of them.

Timing: the slow corner already sits within half a nanosecond on configured
paths of about 20 ns that cross one window (18cbe4b: logic actor ->
window -> shifter -> word network). A seven-hop combinational route adds
roughly 4-6 ns at the slow corner, an estimate from the mux depth not a
measurement. Long routes would need a register per hop or every few hops,
and a routed signal would then arrive a configurable number of clocks late.
That changes the wire-timed contract the compiler relies on (pad_to_sample
and the event timing of every program).

Software: the compiler's router (mapping/router.py, overlap.py) targets the
window topology. A switch grid needs a new router, or a translator from
today's configurations, before any program runs on it.

Physical regularity: switches between PEs suit a regular floorplan. But
goal 3 is about where the placer puts the PEs, and seeded placement
(exp/goal3-regions) already gets grid order 0.48 with no routing cost; the
switch grid does not by itself place anything.

## Recommendation

Not for this tapeout. The design is sound: it is reachable everywhere and
free of loops by construction. But:

- it buys reach that no current or held-out workload is short of;
- it costs 5-13 % of the die, where a timer edge unit (+3 %) recovers
  224 programs;
- it puts multi-hop combinational paths on a slow corner that has no margin,
  or else changes route latency semantics;
- it needs a new compiler router before it runs anything.

Revisit it for the next chip, where it is worth it if workloads become
routing-limited (for example larger grids, where the 3 x 3 neighbourhood
covers a smaller fraction of the die), together with registered hops and a
router that accounts for their latency.

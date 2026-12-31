# Post-CTS area recovery

Project.CompactHoldCells considers only automatically inserted SG13
hold delay cells. It selects a smaller delay or buffer using minimum
slack across the loaded corners. Several edits can consume the same
path slack. Each pass recomputes parasitics and checks the 25 ps guard above
the hold margin. In the first two passes, a buffer that falls inside
the guard can use an intermediate delay cell. A failing delay cell
reverts to its original size. If this fails to converge,
the last pass restores every remaining candidate. Standard hold repair
and legalization run again with the original constraints.

Project.LocalResetTies then pairs dedicated high ties driving inactive
RESET_B pins on configuration latches and flip-flops. Each pair must
share VDD and VSS. Pin half-perimeter at pairing time must fit within
20 µm and the combined lengths of the original two nets. Later
placement repairs can change that distance. After greedy pairing, two
unused ties can each pair with one member of an existing pair if this
does not increase the four loads’ total pin half-perimeter.

On the tapslean4 post-CTS snapshot, the intermediate delay step compacted
1,450 cells instead of 1,135. Timing repair buffer area fell from 64,553
to 63,981 µm². Estimated worst hold and setup slack stayed at +0.08017
and +1.47830 ns before global routing.

Check the actual OpenROAD DEF snapshots with this command.

```sh
python3 -m architecture.placement.profile --run src/runs/grid12 /tmp/grid12.json
```

The hold audit collapses only recognized non-inverting hold cells and
checks other cell types and terminal connections. The reset audit checks
all constant reset loads, at most two sinks per high tie, and unchanged
ordinary signal connections and surviving cell placements.

Before CTS the synchronizer must be a direct private connection.
After CTS, after global-route repair and in the final DEF, the same
check permits a chain of noninverting hold buffers. Each edge must have
exactly two terminals. When a global routing report is available, the
audit adds the estimated wirelength of every segment in this chain.

## GRID12 screening results

Starting from the same post-CTS repair database at d663acf3, the four-thread
trial shrank 1,136 hold cells, added three during timing repair and removed
1,402 ties across 6,236 inactive resets. The worst estimated post-legalization
hold slack was +80.11 ps against an 80 ps repair target.

| First global route | Baseline | 20 µm ties only | Combined |
|---|---:|---:|---:|
| Standard-cell area (µm²) | 604,384 | 594,209 | 589,787 |
| Wirelength (µm) | 3,996,468 | 3,973,658 | 3,974,673 |
| Vias | 317,681 | 315,168 | 315,559 |
| Overflow | 0 | 0 | 0 |
| Hold cells | 2,097 | 2,097 | 2,100 |

Six alternate placement and clock clustering trials left 6–147 units of
overflow. The existing placement and clock settings were retained.
The four-thread combined run finished in 3 h 24 min with zero routing,
KLayout DRC, LVS and hold violations. Extracted worst hold was +85.35 ps.
Slow-corner setup still failed at −4.479 ns, with 645 failing endpoints
compared with 585 at −5.501 ns for the original flow. Treat hold and
area recovery separately from setup closure.

On the subsequent registered tap design at a7d7214, the same steps
compacted 1,135 hold cells and removed 1,454 ties across 6,284 inactive
resets. Both DEF connectivity audits passed. Post-global-route repair
standard-cell area fell from 629,943 to 613,347 µm². Six shared tie nets
exceeded their initial 20 µm span after subsequent legalization, with
a maximum of 30.385 µm. Check extracted corner timing on each new layout.

## Local fanout pruning

Before firm placement and CTS, Project.PruneFanout can remove an inserted
noninverting fanout buffer if the merged net has at most eight loads.
Its pin half-perimeter must fit within the configured distance and the
sum of the two original half-perimeters. The pass skips ports, fixed
cells, protected objects and wired nets. The DEF audit compares all
surviving cells and terminals after collapsing exactly the removed buffers.

These four-thread trials started at the same a7d7214 placement and ran
through the first global route with ordinary CTS and timing repair.
They exclude the compact hold, shared tie and RTL changes.

| Span (µm) | Buffers removed before CTS | Net cell reduction | Area saved (µm²) | Wire (µm) | Vias | Overflow |
|---|---:|---:|---:|---:|---:|---:|
| Disabled | 0 | 0 | 0 | 3,969,684 | 333,538 | 20 |
| 160 | 313 | 301 | 2,101 | 3,952,252 | 332,088 | 16 |
| 320 | 558 | 524 | 3,676 | 3,949,221 | 331,311 | 8 |
| 480 | 689 | 653 | 4,654 | 3,950,899 | 331,056 | 9 |

The 320 µm setting gave the lowest overflow and shortest total wire.
The span limit applies when merging each branch. Placement and timing
repair can subsequently move cells and insert buffers. Recheck extracted
timing and detailed routing on the combined design.

# Placement and routing

[Registered row links, detailed placement from run 3251394](grid12.svg) ·
[Historical placement guides](anchors.svg)

GRID12 uses 36 temporary configuration guides per site plus 75% of each
tile's working registers, rounded up. The placement script identifies the
registers by the Q nets that survive flattening. Shared configuration data,
host parameter inputs and corner I/O are excluded. Each temporal site
contributes nine latches from each instruction half. On L sites, select
one bit per distinct configuration byte before repeating any byte. The
previous random sample put the center of L2 configuration 202 µm from
its switch. Spreading the same 36 guides reduced that to 77 µm.
The switch guides
and upper-left I/O zone stay in place through global placement. All these
guides are released before legalization.

At 72% target density, all twelve PE state and configuration centers were
nearest their own switch. 599 of 664 named PE state registers were nearest
their own switch. State skew was 39.7 µm across rows and 30.2 µm down
columns. Switch skew was 3.8 and 4.8 µm respectively. The two CRC centers
were (200, 204) and (1524, 189) µm. The I/O center was (365, 650) µm.

The west and east playback cursors were at (558, 601) and (1189, 601) µm.
Their row stages descend through y = 423, 255 and 91 µm. The placement
script uses physical switch latch names, since two switches now share one
local configuration byte. It also resolves flattened row register aliases
and places each parameter register group in the middle of its island.

| Instruction data at detailed placement | Shared bus | Row links |
|---|---:|---:|
| Data trees | 8 | 64 |
| PEs per tree | 8 | 1 |
| Maximum leaf loads | 130 | 11 |
| Maximum half-perimeter span | 1,964 µm | 402 µm |

Run `python3 tools/refill_wires.py --check PLACED.def` to trace instruction
latch inputs through buffers and check cursor and row order. The spans above
use cell locations. Add `--lengths lengths.rpt` with OpenROAD output from
`report_wire_length -net * -global_route -file lengths.rpt` to measure the
global routing estimate for each group of trees.

Only the 304 pad latches and 36 edge registers receive upper-left I/O
guides. Following shared boot nets had pulled 317 unrelated registers
and latches into that corner. The post-CTS global routes with corrected
ownership gave the following results.

| Target density | Estimated wirelength (m) | Total overflow | Grid check |
|---|---:|---:|---|
| 66% | 4.310 | 18 | PE 2 configuration misplaced |
| 68% | 4.284 | 12 | PE 2 configuration misplaced |
| 70% | 4.248 | 27 | Pass |
| 72% | 4.174 | 0 | Pass |

At 72%, instruction data trees accounted for 41.0 mm of global routing
and the row registers drove another 45.6 mm, including boot and status.
The shared instruction data trees previously accounted for 96.0 mm.
These groups exclude logic before the first driver. The flow stopped
at global routing. Setup repair reported RSZ-0062 with a 1.5 ns target
margin. Detailed routing and extracted timing remain to be checked.

### Repair area at 72% placement density

See [post-CTS hold and reset tie compaction](physical-repair.md) for
the current optimization and connectivity checks.

These runs start from the same placement before design repair. Area excludes
both SRAM macros and includes clock and timing repair. Wirelength and
overflow are from the first global route, before antenna and post-route repair.

| Hold repair margin | Wire repair threshold | Repair buffers | Standard cells (µm²) | Wire (m) | Overflow |
|---|---:|---:|---:|---:|---:|
| 0.25 ns | 400 µm | 9,195 | 648,381 | 4.174 | 0 |
| 0.08 ns | 400 µm | 7,435 | 619,641 | 4.156 | 2 |
| 0.08 ns | 650 µm | 6,253 | 607,806 | 4.073 | 4 |

On the pre-refactor netlist, the first and third rows above produced
the following detailed-route markers after post-route timing repair.
Iteration 0 is the initial detailed route. These are intermediate counts.

| Hold margin / wire threshold | Initial | Iteration 3 | Iteration 5 | Metal2 at iteration 5 |
|---|---:|---:|---:|---:|
| 0.25 ns / 400 µm | 64,115 | 22,791 | 12,196 | 8,503 |
| 0.08 ns / 650 µm | 56,517 | 14,315 | 5,727 | 4,140 |

At 650 µm, extending the global router from 50 to 100 iterations reduced
overflow from four tracks to one near (601, 227) µm and increased estimated
wirelength to 4.105 m. The flow keeps 50 iterations because it repeats
global routing during repair.

The 650 µm threshold controls when OpenROAD inserts repeaters. The clock
period, uncertainty, fanout limit of eight and electrical checks stay fixed.
With signoff constraints and placement parasitics after CTS repair, the
650 µm run had +0.08 ns fast hold and −0.32 ns slow setup, compared with
+0.25 ns and −1.47 ns originally. Check routed timing before signoff.
Both PE and switch placement checks passed. Each instruction payload bit
still reaches one PE with at most eleven leaf loads.

**Historical density sweep with the shared bus**

| Target density | Global wirelength (m) | Total overflow | State nearest own switch |
|---|---:|---:|---:|
| 58% | 4.847 | 430 | 92.8% |
| 62% | 4.573 | 839 | 93.7% |
| 64% | 4.567 | 661 | 93.1% |
| 66% | 4.464 | 595 | 93.7% |
| 68% | 4.502 | 937 | 94.6% |
| 70% | 4.496 | 829 | 93.8% |
| 72% | 4.501 | 801 | 94.0% |

Every global route in that sweep had congestion. The 64% baseline also put the PE 1
configuration center closer to another switch. These results do not
establish detailed routability or timing closure.

Run `python3 -m architecture.placement.profile --run RUN /tmp/profile.json`
to audit guide counts, SRAM clearance and release. Run
`python3 tools/mesh_placement.py --check --svg grid.svg PLACED.def`
after detailed placement to check grid order, state drift, nearest switch,
I/O and integrity locations. The plot shows configuration latches and
named register outputs. It omits combinational gates and wiring.

`python -m architecture.placement.profile --mapped build/grid12/mapped.v build/grid12/physical.json`
checks the region names, island zones and SRAM pin placements against a mapped
netlist from `make temporal-area LIBERTY=...`. This checks membership before
placement. Actual region occupancy and timing require the physical flow.

## Detailed routing

The global router reserves 48% of Metal2 and 2% of Metal3 capacity via
`GRT_LAYER_ADJUSTMENTS`. This steers vertical wires toward Metal4 and
leaves room for local pin access on Metal2. Keep the global overflow
report and detailed short and spacing counts separate. A zero-overflow
global route can still contain detailed violations.

Changing the reserves from 44% and 5% to 48% and 2% reduced Metal2 demand
by 9.5–9.9% in three paired global-route replays. Via counts rose by
1.3–1.7%. Overflow changed from 23 to 19 on tapslean4, stayed at zero on
compact4 and rose from 8 to 11 on prune320. These replays isolate the
routing settings on archived placements. They do not measure runtime
or violations in detailed routing.

The earlier layer sweep used the same post-CTS database and the 650 µm repair
threshold on the pre-refactor netlist. Both runs entered detailed routing
with five tracks of global overflow. Reserving more Metal2 reduced shorts
and total vias. Typical post-global-route hold slack fell from 0.161 ns
to 0.131 ns. These are intermediate estimates before extraction.

| Metal2 reserve | Initial shorts on Metal2 | Initial vias | Initial markers | Iteration 1 | Iteration 5 |
|---|---:|---:|---:|---:|---:|
| 28% | 23,144 | 337,881 | 56,517 | 40,888 | 5,727 |
| 44% | 14,259 | 331,250 | 43,588 | 27,474 | 3,339 |

OpenROAD writes a DRC report every five iterations. Pass completed
raw reports from one `drt-run-*` directory in iteration order. For example,
run `python3 -m architecture.placement.pressure "$dir"/*.drc-5.rpt "$dir"/*.drc-10.rpt`. It groups marker centers into 50 µm squares and counts
markers with identical rules, layers, sources and centers across reports.
The exported marker count can differ from the optimizer’s internal count.
Use the final DRC, LVS and extracted timing checks for signoff.

## Earlier area measurements

The flattened SG13 typical area measured
474,416 µm² with the stateful PEak cores, registered row links and island parameter registers, up
4.1% from 455,573 µm² with shared refill data. These estimates exclude SRAM macros and routing.

The standalone area probe and the LibreLane synthesis step use different
mapping flows. Compare the same stage across branches. With the stateful PEak cores,
the final LibreLane Yosys report gives **522,050 µm²**, excluding both
SRAM macros. The GDS job for the preceding pushed revision
[`d5c3a04`](https://github.com/WilliamZhang20/protocol-emulator/actions/runs/52420885168/job/162156368355)
reported 483,660 µm². Global overflow was zero there, yet the detailed
router still reported 8,147 violations after its eighth optimization
iteration and the job reached six hours. In comparison,
[`exp/switch-grid`](https://github.com/WilliamZhang20/protocol-emulator/actions/runs/48338497563/job/148426073408)
finished with 511,105 µm². Track detailed routing violations and elapsed
time alongside mapped area.

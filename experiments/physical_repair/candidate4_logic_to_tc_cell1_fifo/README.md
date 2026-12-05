# Candidate-4 logic-to-timer/counter physical screen

Same 15-cell candidate-4+FIFO floorplan and PNR config as the matched
candidate-4 FIFO control (`3007372`). This screen changes only `src/mesh.v`:
cell 1 changes from logic to timer/counter, yielding 4 shifters, 6
 timer/counters, 2 IO, 2 logic and CRC. It tests one same-size generic-resource
reallocation; it is not a product-approved configuration, compiler mapping
claim, or signoff candidate.

The capacity-only demand screen predicts 438/1,030 vs 379/1,030 for candidate
4. PNR results must be compared against the matched FIFO control for mapped
area, GRT overflow/wire/vias, all-corner timing, detailed route, fanout,
antenna, KLayout DRC/LVS, PDN, overlaps and skipped checks. The 1,030 corpus
is stress data, not a product workload.

## Synthesis checkpoint

The Yosys IHP-library synthesis result is 417,168.4356 µm² and 30,556
instances versus 428,167.8576 µm² and 31,633 instances for matched control
`3007372` (−10,999.422 µm² / −2.569%, −1,077 instances). Sequential area
increases by 1,861.5744 µm² (102,876.48 vs 101,014.9056 µm²). Both reports
have zero synthesis check errors and zero unmapped instances. SRAM macro area
is unknown/blackboxed; this is pre-placement synthesis only. Raw state/stat
reports, hashes and scope are in `reports/yosys_area_comparison.json`; no
routing or signoff conclusion follows until PNR completes.

## Post-CTS checkpoint

Matched stage 45, before global routing, shows stdcell area 524,576 vs
539,388 µm² (−14,812) and estimated wirelength 1,718,760 vs 1,771,930 µm
(−53,170). Slow-corner setup WNS improves by 1.090 ns (−13.671 vs
−14.761 ns), but setup violations increase from 882 to 1,482. Fast-corner
hold WNS worsens by 0.015 ns and hold violations rise from 2,053 to 2,091.
Fanout increases 146→152; estimated power increases 0.00755871→0.00767170 W.
This is lower area and estimated wire, with a worse violation count and a
small power increase; it is not a timing win or signoff result. Final route
and STA may change these values. Matched reports, hashes and limitations are
in `reports/postcts_checkpoint_comparison.json`.

## Global-route checkpoint

GRT completed with 22 overflow units (M2 5, M3 15, M4 2), versus 28
(M2 5, M3 18, M4 5) in control `3007372`. GRT wirelength is 2,705,083 vs
2,756,253 µm (−1.86%); vias are 273,405 vs 282,174 (−3.11%); stdcell area
is 524,576 vs 539,388 µm² (−2.75%). This is a favorable area/congestion
screen at GRT. Detailed route, final STA, fanout/antenna, KLayout DRC/LVS,
PDN/overlap and Magic remain open, so it does not prove final physical fit.
The GRT report and metrics are hash-archived in
`reports/global_route_comparison.json`.

The matched post-GRT antenna-repair stage clears OpenROAD antenna checks for
both runs. The mix variant needed 42 diodes versus 36 in control; at that
stage it remains 13,433 µm² lower in stdcell area (−2.47%), with 54,950 µm
less global-route wire (−2.00%) and 4,717 fewer GRT vias (−4.84%). This is
still before DRT and final STA; the antenna clear is not final signoff.
Matched raw states and hashes are in
`reports/post_antenna_repair_comparison.json`.

At matched stage 51 after GRT/antenna repair, slow-corner setup WNS remains
−13.671 ns vs −14.761 ns in control, but setup violations are 1,482 vs 882.
Fast-corner hold WNS is −0.927 vs −0.912 ns, with 2,091 vs 2,053 violations;
fanout is 153 vs 147. Antenna remains zero for both at this checkpoint. The
variant retains its area/wire benefit, but its greater timing-violation count
remains a material risk. This is before detailed route; see
`reports/postgrt_timing_comparison.json`.

## Compiler placement/routing census (2026-12-03)

The corrected GroupsRRG compiler census completed on the same 1,030 programs
(30 standalone + 1,000 generated combinations, seed 13). P12 maps **438/1,030**;
all **592 refusals are resource-class**, with **zero placement/routing-class
failures**. This equals the earlier 438 capacity-only estimate, compared with
candidate 4's 379/1,030 on the same corpus: the added timer/counter recovers
59 stress-corpus programs. It is still an unweighted generated stress set, not
product coverage or a physical-fit claim. Exact result SHA-256:
`3cc17ab2b1de2afd8143d099d43ee8493e219aecb4514f95aff3801892f8d458`.
Initial result is archived at `compiler/placement_routing_census_initial.json`;
a follow-up run is adding per-program exact shortage reasons for the 592
remaining resource failures.

### Residual resource failures

The detailed census records a reason for every one of the 592 resource
refusals. Shortage incidences overlap by program (1,148 incidences total):

| Exact shortage | Programs |
|---|---:|
| timer + counter: 7 > 6 merged resources | 526 |
| logic: 3 > 2 | 229 |
| IO drivers: 5 > 4 | 216 |
| shifters: 5 > 4 | 108 |
| logic: 4 > 2 | 58 |
| shifters: 6 > 4 | 11 |

The same-size logic→timer/counter trade therefore reduces one shortage axis
while introducing logic shortages. Candidate 4's earlier census has 651
resource refusals, not 641; these are overlapping demand patterns, not 651
distinct unsupported protocols. The detailed per-program census is
`compiler/placement_routing_census_detailed.json` (SHA-256
`df0c79f1d64a9a90c7cdeae98b5fd9ff374465209516cc3068832dff391d2dac`).

## Live PNR update (2026-12-03 15:42 UTC)

P12 physical job `3009952` remains active. Its first detailed-route pass
reached one optimizer violation, but post-route antenna analysis found 37
violations and inserted 39 diodes. The antenna-repaired reroute is in DRT
iteration 0; its latest checkpoint is 80% with 706 intermediate violations.
This is optimizer state, not final DRC. Final route DRC, post-route STA, KLayout,
At this 15:45 snapshot, P12's LVS, standalone Magic and remaining PNR stages
were still pending. The lower area and GRT wire/overflow were intermediate
evidence, not a selected fabric or signoff result; subsequent terminal results
are documented below.

## Terminal PNR and post-route STA (job 3009952, 2026-12-03 15:55 UTC)

The antenna-repaired DRT pass now reports zero detailed-route DRC. It inserted
39 diodes; antenna violations fell from 37 to **one net/pin**, not zero. At the
post-route STA checkpoint (stage 63/64 input), the variant has:

| Metric | Logic→TC variant | Matched candidate-4 FIFO control | Delta |
|---|---:|---:|---:|
| Stdcell area | 529,921 µm² | 543,366 µm² | −2.47% |
| Detailed-route wire / vias | 2,026,554 µm / 277,550 | 2,071,094 µm / 288,917 | −2.15% / −3.93% |
| Slow setup WNS / violations | −0.995 ns / 19 | +1.477 ns / 0 | Fails timing |
| Fast hold WNS / violations | +0.259 ns / 0 | +0.253 ns / 0 | Passes hold |
| Fanout violations | 153 | 148 | Worse by 5 |
| Antenna nets/pins after repair | 1 / 1 (39 diodes) | 2 / 2 before ECO | Still nonzero |

This is a real physical tradeoff: the resource mix improves area and routed
wire/vias, but the −0.995 ns slow setup and 19 violations make it a timing
no-go under current timing objectives. It does not support selecting the
variant despite its +59-program improvement on the generated stress corpus.
PNR job `3009952` completed with exit 0. Detailed-route DRC, KLayout DRC and
LVS are all zero. One antenna net/pin remains after 39 diodes; max fanout is
153, and 22 Magic overlap findings remain with the gate disabled. The flow's
manufacturability report marks antenna as failed and LVS/DRC as passed. The
exact final GDS is archived at `gds/tt_um_protocol_emulator.gds` (SHA-256
`469cce94481ed70954588b5c3b36124808a587ff60d93e88b069a5cb312a158f`).
Standalone full-rule Magic job `3010779` completed with exit 0. Its report has
116,198 raw markers; dynamic classification puts every marker center inside
the two SRAM macro boxes (58,100 and 58,098; zero outside or ambiguous).
Compared with two standalone SRAM reports, per-rule deltas are +7 N-well
spacing and +15 contact-overlap boundary markers. This localizes the findings
to SRAM integration; it is not a clean Magic report or independent macro
qualification. The report, log, classification, and hashes are archived under
`reports/`. The completed PNR still does not establish zero-exception signoff.
The exact post-route DRT, antenna, slow-setup, fast-hold and stage-64 input
state reports used above are copied under `reports/post_route_*` and
`reports/post_antenna_repair_*`; their hashes are in
`reports/post_route_checkpoint_SHA256SUMS`.

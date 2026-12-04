# Candidate-4 fabric and SRAM decision matrix

Evidence snapshot: 2026-12-03. This matrix keeps compiler capacity, RTL pin
simulations, candidate-4 CI, and candidate-4-native physical runs separate. The
1,030-entry corpus is 1,000 generated held-out combinations plus 30 known
single programs; it is a stress set, not a product-weighted requirements set.

## Coverage versus physical cost

| Variant | Stress corpus mapped | Final stdcell area | GRT overflow | GRT wire / vias | Slow setup | Other measured exceptions |
|---|---:|---:|---:|---:|---:|---|
| Candidate-4 3x5 + FIFO, matched native control (`3007372`) | 379/1,030 for candidate-4 resource profile | 543,366 µm² | 28 | 2,756,253 µm / 282,174 | +1.477 ns, 0 | fanout 148; antenna 2 before ECO; PDN 834 and overlaps 22 with gates disabled; Magic DRC skipped |
| Candidate-4 FIFO + CTS-6 (`3009363`) | 379/1,030 | 549,899 µm² (+1.20%) | 28 | 2,767,629 µm / 284,065 | +0.606 ns, 0 | detailed route/KLayout/LVS 0; fanout 1; antenna 1; PDN 834 and overlaps 22 with gates disabled; Magic 116,190 markers, all centers macro-localized (not clean Magic) |
| Candidate-4 alternate `crc6cand_3` placement (`3009745`) | 379/1,030 | 541,996 µm² (−0.25%) | 35 (+7) | 2,771,236 µm / 282,656 | −1.506 ns, 28 | detailed route/KLayout/LVS 0; fanout 145; antenna 4 after 47 diodes; overlap 22; Magic 116,192 markers, all centers macro-localized (not clean Magic) |
| Same-size logic→TC trade (`3009952`) | 438/1,030 (+59) | 529,921 µm² (−2.47%) | 22 (−6) | 2,705,083 µm / 273,405 | −0.995 ns, 19 | detailed-route DRC/KLayout/LVS 0; antenna 1 after 39 diodes; fanout 153; 22 disabled-gate overlaps; Magic 116,198 markers, all macro-localized (not clean); timing no-go |
| Candidate-4 3x5 no-FIFO, CTS clustering size 6 (`3007462`) | 379/1,030 | 544,768 µm² (+1.31% vs no-FIFO control) | 15 | 2,748,765 µm / 282,027 | +0.052 ns, 0 | fanout 0 (142 cleared); antenna 2; PDN 834 and overlaps 22 with gates disabled; Magic DRC skipped |
| Generic 3x6 + FIFO (`3008422`) | 911/1,030 | 604,651 µm² (+11.28%) | 40 (+12) | 2,985,494 µm (+8.32%) / 318,141 (+12.75%) | −1.605 ns, 43 | fanout 157; antenna 3 before ECO; PDN 834 / overlap 22; Magic DRC skipped |
| Generic 3x6 no FIFO (`3008462`) | 911/1,030 | 601,786 µm² (+11.91% vs matched 3x5 no-FIFO) | 22 (+9) | 3,032,352 µm (+10.61%) / 319,512 (+13.29%) | −2.070 ns, 51 | fanout 153; slow slew 9; antenna 4; PDN 834 / overlap 22; Magic DRC skipped |
| Generic 3x6 + FIFO after antenna ECO (`3008924`) | same mapped contract as 3x6 + FIFO | 604,667 µm² | inherited route; ECO adds diodes | 2,218,712 µm detailed-route wire / 331,788 vias | −1.605 ns, 43 | antenna 0; fanout 157; overlaps 22; KLayout DRC/LVS/route DRC zero; Magic DRC skipped; PDN violation count not reported by continuation |

The 3x6 mapping increase is 532 entries in this generated stress corpus, but
the completed native routes show that the current 3x6 implementation does not
fit timing and routing objectives. The ECO removes antenna violations; it does
not change negative setup slack, fanout count, or overlap findings.

An additional regression-derived, non-product-approved screen uses the 30
established standalone programs plus four generated concurrent combinations.
Candidate 4 maps 33/34; ABI-safe 3x6 maps 34/34, with no routing failures in
either screen. Candidate 4's only refusal is
`combo_srx37_spi1h8_stx37`, which requires six timers and seven merged
timer/counter resources against candidate 4's five. Thus the extra two timer
slots in the evaluated 3x6 mix fix one named screen case. This is a stronger
lead than a random corpus-only count, but the four concurrent cases are
synthetic and the set has no approved rate, duration, pin-service or priority
contract. The 3x6 variant that supplies those resources still adds ~11% area
and fails setup by 1.6–2.1 ns in matched physical runs. See compiler
[`PRODUCT_SCREEN_V0.md`](../../../protocol-emulator-compiler/experiments/arch_study/PRODUCT_SCREEN_V0.md)
and its hashed input manifest; this result motivates a product decision, not a
fabric selection.

The worst slow-corner setup path in the ECO report starts at `fabric.rd_active`
and ends at `fabric.fabric.words.e_q[1]`. The matched 3x5+FIFO report's
worst path starts at `fabric.cells[2].logic_.tile.core.pool[9]` and ends at
`fabric.cells[7].shifter.tile.core.skip_left[2]`. This names a concrete
3x6 timing cone for follow-up placement/logic inspection; the endpoint change
alone does not establish the cause of the 3x6 regression.
Capacity-only alternatives within or beyond the 18-PE budget are catalogued
in the compiler's
[`EXPERIMENTS_NEXT.md`](../../../protocol-emulator-compiler/experiments/arch_study/EXPERIMENTS_NEXT.md).
The demand-only alternatives are:

| Capacity-only profile (CRC reserved) | Total PE slots | Stress corpus mapped | Physical implementation |
|---|---:|---:|---|
| 4 shifters / 7 TC / 3 IO / 3 logic | 18 | 911/1,030 | Candidate-4-native 3x6 route exists; fails slow setup and route-pressure target |
| 5 shifters / 7 TC / 3 IO / 2 logic | 18 | 732/1,030 | None |
| 5 shifters / 7 TC / 2 IO / 3 logic | 18 | 803/1,030 | None |
| 5 shifters / 6 TC / 3 IO / 3 logic | 18 | 493/1,030 | None |
| 5 shifters / 7 TC / 3 IO / 3 logic | 19 | 961/1,030 | Exceeds current 18-PE fabric |
| 6 shifters / 7 TC / 3 IO / 4 logic | 21 | 1,030/1,030 | Exceeds current 18-PE fabric |

These are capacity upper bounds only. None of the unbuilt profiles has
candidate-4 RTL, ABI, area, placement or route evidence. The same-size
5-shifter swaps all map fewer corpus entries than the current 4-shifter mix.

A new demand-only sweep of profiles one PE away from candidate 4 narrows the
next compiler/physical comparison. The current 4-shifter / 5-TC / 2-IO /
3-logic mix maps 379/1,030. Within the same 15 total PEs, trading one logic
cell for a TC maps 438 (+59), while trading logic for a fifth shifter maps
424 (+45). Adding a 16th PE as a TC maps 443 (+64); adding it as a shifter
maps 429 (+50); adding IO or logic maps 379. These are capacity-only upper
bounds from the generated corpus. The one-PE additions exceed the 3x5 count,
and none has compiler placement, candidate-4 RTL, or route evidence. They also
do not clear the v0 concurrent case that needs seven merged TC slots. Script
and exact output: compiler `resource_mix_trade.py` and
`resource_mix_trade_results.json`.

The separate official candidate-4 CI GDS is not the 3x6 variant: it reports
544,178 µm² stdcell area, 89 GRT overflow, +1.201 ns setup, 150 fanout
violations, 3 antenna pins, 971,490 PDN findings and 44 overlap findings with
those gates disabled. Its GDS/GL jobs and Tiny Tapeout precheck passed. The
precheck's nine checks passed; archived SG13 DRC, zero-area, and pin-label XML
reports have zero items. Standalone full-rule Magic
completed as job `3008922` and reports 116,191 raw markers,
all centers inside the two SRAM macro boxes, with +5/+10 per-rule deltas
against two standalone SRAM reports. This is localization evidence, not a
clean report or approved exception. The precheck does not close the remaining
physical-flow findings or establish zero-exception manufacturing signoff.
Neither green CI nor clean routed,
KLayout, or LVS checks establish zero-exception signoff.

## Candidate-4 fanout / FIFO combination

The completed no-FIFO CTS-6 run (`3007462`) clears 142 max-fanout violations
with +0.052 ns slow setup slack, but retains two antenna violations and has
PDN, overlap and Magic DRC gates disabled. The FIFO matched PNR (`3007372`)
improves slow setup by 1.307 ns over its no-FIFO control, at +1.047% standard-
cell area, +15 GRT overflow and +6 fanout violations. These separate runs do
not show whether the two changes combine favorably. Matched FIFO + CTS-6
candidate-4 physical job `3009363` completed; its exact inputs and comparison
criteria are in the compiler experiment ledger P10 and
`/scratch/wzhang20/eda/candidate4_fifo_cts6/experiment_manifest.json`. It
reduces but does not eliminate fanout and antenna findings. Full-rule Magic is
still running separately; do not treat this as zero-exception signoff.

## Stream service and SRAM decision

- In the matched candidate-4-native 3x5 PNR A/B, the two-byte RX FIFO adds
  5,630 µm² stdcell area (+1.047%), +15 GRT overflow units, +0.4% GRT wire,
  +0.6% detailed-route wire, +6 fanout violations and one residual antenna
  net/pin. It improves slow setup slack by +1.307 ns and hold by +0.024 ns;
  routed DRC/KLayout DRC/LVS are zero on both sides, with the same 834 PDN
  findings and 22 overlap findings under disabled gates. It adds elasticity,
  but the measured 3x5 stream test passes through 3.571 Mbaud and the FIFO
  variant overruns at 4.167 Mbaud. The no-FIFO 3x5 point was measured through
  3.571 Mbaud; 4.167 Mbaud was not measured for that no-FIFO test. FIFO passes a finite 8-byte
  slow-service case; that is an elasticity benefit, not increased SRAM
  bandwidth. Matched reports:
  [`candidate4_fifo_vs_nofifo_3007372_3007430`](candidate4_fifo_vs_nofifo_3007372_3007430/).
- Candidate-4-native 3x6 FIFO and no-FIFO pin sweeps both pass the tested
  32-byte RX2/TX1 cases at 2.500, 3.125 and 3.571 Mbaud and both overrun at
  4.167 Mbaud; no-FIFO overruns earlier at 4.167 Mbaud. Rate is computed from
  the `.spt` `FAST` bit-period and 50 MHz fabric clock. The four-point RTL
  slice is not a maximum-rate claim. Conditions and logs:
  [`rate_sweep_summary.md`](candidate4_3x6_mapped_20261203/rate_sweep_summary.md).
- The candidate-4 3x5 FIFO host-start-delay sweep passes every tested offset at
  3.571 Mbaud (`fast14`). At 4.167 Mbaud (`fast12`), offsets 0–80 overrun and
  100–140 pass. The latter sample extends beyond one 120-cycle 8N1 byte time.
  SRAM traces
  report zero waits/conflicts for every point. This is service-schedule
  sensitivity, not evidence of an SRAM bandwidth limit.
- Existing two-bank traces likewise show no measured bank contention. A
  second endpoint may change placement or avoid host-held staging; it does not
  create another physical port on a bank. There is no measured basis to change
  SRAM bandwidth/arbitration. Keep SRAM unchanged until a required workload
  shows reproducible wait/conflict cycles or sustained grant saturation.

## Current decisions and remaining gates

### Same-size logic-for-timer screen for generic capture

A 3x5 `4 shifters / 4 timers / 2 IO / 4 logic / 1 CRC` screen was compiled
and simulated to test the generic capture/compare path. Its 15-PE map is
`lg lg lg lg tc / tc crc sh io sh / sh io tc sh tc`. The I3C SDR target passes
all four top-level pin/host cases on this mix. Across 70 `examples/**/*.spt`
sources, 38 mapped; among the established logic workload set, `spi`,
`usb_device`, and `usb_device_in` fail because each requires five merged
timer/counter resources while this mix supplies four. No physical run was
made, so area, timing, routing, congestion, and signoff are unknown. This is
an explicit Pareto point, not a promotion: it demonstrates that a static
logic-for-timer swap alone does not meet the requirement to retain the
existing workload support. Detailed counts are in
[`candidate4_3x5_resource_mix_screen_20261204.json`](candidate4_3x5_resource_mix_screen_20261204.json).

1. Do not adopt 3x6 as currently implemented: the stress-coverage gain comes
   with about 11% more stdcell area and worse route pressure, and slow setup
   fails by 1.6–2.1 ns. Any new placement/resource topology needs its own
   matched full physical run.
   For product-facing prioritization, first decide whether the single v0
   missing concurrent case is required; if yes, explore a timer/counter-led
   resource addition or different compiler placement while preserving
   protocol-agnostic hardware, then prove ABI, area, timing and route fit.
2. No SRAM bandwidth change is justified by current evidence.
3. The candidate-4 3x6+FIFO ECO is an antenna fix, not signoff closure.
   Original 3x6+FIFO full-rule Magic job `3008919` completed and reports
   116,195 raw markers. All marker centers are inside the two SRAM macro
   placement boxes; per-rule comparison to standalone SRAM is exact at 2x
   except 8/11 SRAM-boundary marker deltas. This is macro-localized evidence,
   not zero DRC or a waiver. Report and classifier are archived at
   [`candidate4_3x6_fifo_magic_drc_3008919`](candidate4_3x6_fifo_magic_drc_3008919/).
   ECO-GDS `3008952` completed and reports 116,195 raw markers, all centers
   inside the two SRAM macro boxes; its per-rule deltas to standalone SRAM
   match original 3x6+FIFO (+8/+11 boundary-marker differences). The ECO
   classifier/report are archived under
   [`candidate4_3x6_fifo_antenna_eco_3008924`](candidate4_3x6_fifo_antenna_eco_3008924/).
   No-FIFO `3008921` completed with 116,190 raw markers, all centers inside
   SRAM macro boxes, and +5/+9 boundary-rule deltas. Its hashed report and
   classification are archived in `candidate4_3x6_nofifo_3008462/`. CI-GDS
   Magic `3008922` is complete and macro-localized; its hashed report and
   dynamic classification are archived in `candidate4_ci_47071355054/`. CI
   Tiny Tapeout precheck remains active.
4. Product-weighted concurrency/rate requirements, I3C pin-level coverage,
   anneal0 locality comparison, full Magic disposition, and required enabled
   electrical/manufacturing gates remain open.

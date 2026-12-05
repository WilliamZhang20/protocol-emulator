# 17-active matched PNR interim evidence (job 3014922)

Exact KLayout-streamout GDS SHA-256: `6c3810f17f97132017f9c4f48533953d6caa82e5c6ca6d92df66da5e490ba4a4`.

At 2026-12-04 04:53 UTC, the flow had completed detailed route, post-route STA, IR analysis, and both streamouts. The Slurm job remained active in enabled Magic DRC; its log and report were zero bytes at that observation. KLayout DRC, LVS, and final manufacturability reports were not yet available. This is interim evidence, not signoff.

- Detailed route: 0 final route DRC errors; 2,213,996 µm routed wire and 321,617 vias after antenna reroute. The DRC XML contains no items.
- Antenna: the post-repair report has 0 violating nets and 0 violating pins; 51 diodes were inserted for the original 49-net/49-pin finding.
- Electrical STA: fast and typical setup pass; slow-corner setup fails with WNS −3.756826 ns, TNS −92.9313 ns and 70 violating paths (65 reg-to-reg). Hold, max-capacitance, max-slew, and max-fanout counts are 0 in all reported corners. The STA unannotated-driver filter saw 121 initially and 0 partially unannotated drivers after filtering; preserve this flow qualification detail with the final STA package.
- Worst slow setup path: `fabric.fabric.cells[7].crc.tile.core.additive` to `fabric.rd_left[10]`. The launch net had 4,935 loads before repair and the path crosses a long buffer/logic chain. Its launch and endpoint registers are 1,154.9 µm apart by placed cell centers, measured from the exact detailed-route DEF (both are the same standard-cell master). This points to high-fanout fabric routing and CRC-to-word/SRAM-reader locality as a general timing issue; this distance is not routed path length.
- IR: the report says all VPWR/VGND shapes are connected and worst drop is about 0.02%. `VSRC_LOC_FILES` is unset, so treat this as an estimate, not qualified IR signoff; complete the required electrical/foundry checks.
- Post-route total instance area is 706,078 µm²: 607,240 µm² standard cells and 98,838.5 µm² SRAM macros; total utilization is 58.44% of the fixed core. Timing-repair buffers account for 119,716 µm².

The matching reports and metrics are in this directory. The routed GDS itself remains in the Slurm scratch run tree and is identified by the hash above. Do not promote 17-active: the setup failure is a hard-gate failure even if remaining physical checks pass.

## Final flow result (2026-12-04 05:20 UTC)

Slurm job `3014922` terminated `FAILED` (`ExitCode=2:0`) because the enabled
Magic full-chip DRC gate reported **116,192 findings**. The separate KLayout
DRC report has zero rule violations, and Netgen reports `Circuits match
uniquely` with zero device, net, property, or unmatched-pin differences. The
Magic checker also reports **24 illegal overlaps**. These tools have different
rule decks and must not be collapsed into one pass/fail number. The full Magic
report is archived here; its findings have not yet been classified by geometry
or waived.

The post-route slow setup failure remains WNS −3.756826 ns, TNS −92.931290 ns,
and 70 paths. Antenna is zero after 51 diodes. The IR report remains
unqualified because `VSRC_LOC_FILES` is unset. The flow failure, timing result,
and overlap findings independently disqualify this candidate. Exact-GDS result
hash and archived raw-report hashes are in `final_signoff_snapshot.json` and
`manifest.json`.


The report was parsed into seven rule-name buckets (all 116,192 coordinate
records accounted for). The largest are 61,440 `M2.d` minimum-area records and
51,916 generic “Can't overlap those layers” records; the other five buckets
contain 2,836 records combined. All 116,192 reported rectangles are fully contained within one of the two
SRAM macro LEF/DEF bounding boxes (58,096 per macro); none lie outside or cross
a macro boundary. That is strong evidence these are macro-interior findings,
not fabric standard-cell geometry. It is still geometric attribution only: it
does not establish the macro waiver/certification or whether the full-chip deck
should exclude this hard macro. Do not waive them without the foundry/PDK macro
signoff basis. The parser output and source-report SHA-256 are in
`magic_drc_rule_inventory.json`. Until each rule bucket is attributed against
the exact GDS hierarchy, these remain unresolved findings, not waivers.


### Qualification of the full-GDS Magic result

This PNR run explicitly overrode `MAGIC_DRC_USE_GDS=1`. The project config
comment says the IHP foundry SRAM is hardened and Magic should DRC the top-level
DEF/LEF integration view (`MAGIC_DRC_USE_GDS=0`); KLayout remains the physical
GDS DRC. The 116,192 Magic coordinates are fully inside the two SRAM macro
bounding boxes, so the failed full-GDS Magic gate is a mode mismatch and does
not establish 116,192 fabric defects. A standalone Magic integration-view run
(`3015883`) is checking the exact routed DEF in the configured mode. The
17-active timing failure is independent and remains disqualifying.

## Canonical Magic SRAM integration check

Standalone job `3015883` reran Magic DRC on the exact saved routed DEF with the
project setting `MAGIC_DRC_USE_GDS=0` (hardened SRAM internals are not DRC'd as
fabric). This reports four top-level M3.f spacing findings. The exact report
is `magic_lef_integration_drc.rpt`, its run log is
`magic_lef_integration.log`, and `magic_lef_integration_summary.json` records
the four coordinates and exact DEF/report hashes. These are unresolved physical
integration errors. The earlier 116,192 full-GDS markers were from the
noncanonical experiment (`USE_GDS=1`) and all lie inside the SRAM macro boxes;
they are not the relevant top-level Magic finding count. KLayout GDS DRC remains
zero; the candidate still fails slow setup independently.

# Candidate-4 CI GDS and gate-level evidence — workflow 47071355054

The repaired candidate-4 workflow (`af68749`) completed GDS and its GL pin
suite successfully. Tiny Tapeout precheck `144229014356` subsequently completed
successfully. CI success does not establish zero-exception physical signoff: the
flow disables Magic DRC, PDN violation errors and illegal-overlap errors, and
its final metrics retain antenna and fanout violations.

## Extracted physical metrics

| Metric | Result |
|---|---:|
| Stdcell area | 544,178 µm² |
| SRAM macro area | 98,838.5 µm² |
| GRT overflow | 89 (M2 23, M3 61, M4 5) |
| GRT wire length | 2,785,708 µm (OpenROAD congestion log: 2,795,565 µm) |
| Detailed route wire / vias | 2,093,644 µm / 290,929 |
| Slow setup slack / violations | +1.201 ns / 0 |
| Fast hold slack / violations | +0.237 ns / 0 |
| Max fanout violations | 150 |
| Max slew / capacitance violations | 0 / 0 |
| Detailed route DRC | 0 |
| KLayout DRC / LVS | 0 / 0 |
| Antenna nets/pins remaining | 3 / 3 |
| Power-grid findings / gate | 971,490 / disabled |
| Magic illegal-overlap findings / gate | 44 / disabled |
| Magic DRC | skipped (`RUN_MAGIC_DRC=false`) |
| GL compiled-program suite | `chip_compiled_programs` passed |

The antenna report lists `net11258` at `_45064_/A` (Metal2 ratio 239.81/200),
`net2470` at `fanout2469/A` (Metal3 227.77/200), and `net4075` at timer-cell
configuration storage (Metal3 105.93/200). The PDN checker produced 971,490
findings, mostly PSM-0038/0039, while `ERROR_ON_PDN_VIOLATIONS=false`. The
44 overlap findings are also not an enabled failure gate.

The final CI GDS has SHA-256
`e9c1dc10bd602dc2585f5b211eda3be13f272fc38dc82c881d24d8696becd276`.
A standalone full-rule Magic DRC job `3008922` completed with exit 0 against
this exact GDS because the configured CI flow skipped Magic DRC. The GDS hash
was verified as
`e9c1dc10bd602dc2585f5b211eda3be13f272fc38dc82c881d24d8696becd276`, matching
the archived CI GDS. Its report has 116,191 raw markers (SHA-256
`26435faf1175a9b5f9f7cc21407a43b8562df3b82487ddc0dc20dffd6b096d4b`). The
dynamic placement classifier finds all marker centers inside the two SRAM
macro boxes: 58,097 and 58,094 per macro, with none outside. Per-rule counts
match two standalone SRAM reports except for +5 N-well-spacing and +10
contact-overlap boundary markers. This localizes the Magic findings to the
SRAM geometry; it is not a clean Magic report or independent macro
qualification. `classification_dynamic.json` records report, macro-report,
resolved-config and LEF hashes; the report, invocation, environment and Slurm
log are archived alongside it. Tiny Tapeout precheck `144229014356` in
workflow `47071355054` has now completed successfully; see the archived
precheck reports below.

The archived GL `results.xml` contains only `chip_compiled_programs`. That
test's configured GL subset does not include `i3c_sdr_target`, so this green GL
job provides no evidence for I3C pin behavior. I3C's separate 5-of-8 ENTDAA
failure remains open.

The CI `tt_submission` artifact was downloaded for input verification. Its
GDS SHA-256 matches both `final_gds.gds` and the standalone Magic input exactly
(`e9c1dc10...d276`). `precheck_input_manifest.sha256` records all artifact file
hashes and was checked successfully against the downloaded artifact. This
ties the completed precheck to the same GDS examined by the standalone scan.

The completed precheck's `precheck_reports/results.md` reports success for all
nine checks. The archived SG13CMOS5L DRC, zero-area, and pin-label-overlap XML
reports each contain zero items. The report artifact was downloaded from
workflow `47071355054` and archived with the complete precheck job log under
`precheck_reports/` and `precheck_job.log`; its uploaded artifact ID was
`15739199991` (SHA-256 `90c4a83e007b39a5d4ac87e9c9db85ea27254cc9be9f36f0d53ec0f2ebab504d`).
The archived precheck log also prints `PreCheck DRC enabled: false`. Therefore
the zero-item KLayout report is useful exact-GDS evidence, while the green
precheck status alone must not be presented as an enforced zero-DRC release
gate.

The public precheck action source for this run's ref selects the IHP
KLayout SG13CMOS5L DRC, zero-area, top-cell/boundary/layer/cell-name and pin
checks. Its Magic DRC check is enabled only for sky130A and gf180mcuD, not
`ihp-sg13cmos5l`; the separate full-rule Magic scan above is additional
evidence, not an action gate. The CI precheck passed, but the standalone Magic
markers are not a clean result.

## Gate enablement audit

This inventory is from the archived `resolved.json`, reports and workflow
state for this exact GDS, not a claim that every tapeout signoff category ran.

| Check | Evidence and setting | Disposition |
|---|---|---|
| Detailed-route DRC | `ERROR_ON_TR_DRC=true`; detailed-route log reports zero final violations | Ran and passed configured route check |
| KLayout physical DRC | `RUN_KLAYOUT_DRC=true`, `ERROR_ON_KLAYOUT_DRC=true`; archived report is zero | Ran and passed configured physical DRC |
| LVS | `RUN_LVS=true`, `ERROR_ON_LVS_ERROR=true`; archived log reports zero | Ran and passed configured LVS |
| Antenna | antenna repair enabled; report retains 3 violating nets/pins | **Not clean** |
| Timing and fanout | MCSTA/SPEF enabled; slow setup +1.201 ns and fast hold +0.237 ns, but 150 max-fanout violations remain | Timing slack is positive; fanout is **not clean** |
| Power grid / IR drop | `RUN_IRDROP_REPORT=true`, but `ERROR_ON_PDN_VIOLATIONS=false`; report has 971,490 findings | Diagnostic ran; violations were not an enabled error gate |
| Magic DRC | `RUN_MAGIC_DRC=false`; separate full-rule scan `3008922` completed on the exact archived GDS | 116,191 raw markers, all centers inside the two SRAM macro boxes; macro-localization evidence, not a clean report or foundry qualification |
| Magic illegal overlaps | `ERROR_ON_ILLEGAL_OVERLAPS=false`; report has 44 findings | Findings are present with the failure gate disabled |
| ESD, latch-up and electrical pad qualification | No such reports are present in this archive | Not established by this CI run |
| Tiny Tapeout precheck | workflow `47071355054`, job `144229014356`, completed successfully; all nine checks passed; SG13 DRC / zero-area / pin-label XML reports contain zero items | Passed for this exact submitted GDS; does not cover the residual physical-flow exceptions above |

The CI flow's zero detailed-route DRC, KLayout DRC and LVS results are valid
for those checks. They do not erase remaining antenna/fanout findings, enabled
gate omissions, or categories for which this run has no report. The archived
GDS hash above is the identity for these results; do not transfer the gate
inventory to another variant.

Archived files include final metrics and resolved config, route/antenna/DRC/LVS
logs, GL results, GDS, and SHA-256 manifest. The separate full-rule Magic
artifacts are `drc.magic.rpt`, `magic_drc_full_slurm.log`,
`magic_drc_full_env.tcl`, `run_magic_drc_full.sbatch`, and
`classification_dynamic.json`; the latter includes the exact GDS SHA-256.
`precheck_input_manifest.sha256` covers the downloaded `tt_submission` input
artifact. The separate precheck report artifact and job log are archived under
`precheck_reports/` and `precheck_job.log`.

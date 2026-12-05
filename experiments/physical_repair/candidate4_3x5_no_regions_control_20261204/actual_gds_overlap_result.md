# Candidate-4 3x5 actual-GDS overlap extraction

- Input: completed M3-blockage trial job `3018290`, exact GDS SHA-256
  `95d3f43026f998138db99b4bff66f2926884349fee6e26f1f54441db5e94aae9`.
- Replay: job `3019152`; starts from the completed manufacturability state and
  runs only Magic SPICE extraction plus `Checker.IllegalOverlap`. The replay
  sets `MAGIC_EXT_USE_GDS=1`, `MAGIC_EXT_ABSTRACT_CELLS=["^$"]`,
  `ERROR_ON_ILLEGAL_OVERLAPS=1`, and skips the already measured Magic DRC step.
- Result: the enabled checker fails on **27 Magic extraction overlap
  findings**: 23 pwell/nwell intersections and 4 rmetal/metal intersections.
  Six separate extraction feedback entries report missing terminals on decap
  fillers; they are not part of the 27 overlap count.
- Candidate-specific coordinate classification uses the actual feedback boxes
  at CIF scale 0.005 µm/unit and the exact final DEF (`UNITS DISTANCE MICRONS
  1000`). All 27 overlap-box centers fall inside SRAM bank 0's macro bounds at
  `(2.88, 81.0)` µm, size `146.88 × 336.46` µm. None fall inside bank 1, in
  inter-cell space, or in the standard-cell fabric. Thus these are findings
  from extracting geometry inside the hardened SRAM macro, not top-level
  placed-cell overlaps. This classification does not waive or independently
  qualify the macro's internal geometry.
- The same candidate's separate KLayout DRC reports zero markers across 333
  rules, its Magic DRC count is zero, and Netgen uniquely matches 41,721 devices
  and 41,666 nets. The extraction checker is therefore a macro-view/model
  qualification issue; obtain the applicable SRAM IP/foundry signoff basis
  before deciding whether this check is applicable to the hardened macro.
- The extraction log, feedback, configuration, and full reports remain in
  `/scratch/wzhang20/eda/candidate4_3x5_bist_m3_blockage_20261204/src/runs/candidate4_3x5_actual_gds_overlap/`.
  Reproduction script: [`run_actual_gds_overlap.sbatch`](run_actual_gds_overlap.sbatch).

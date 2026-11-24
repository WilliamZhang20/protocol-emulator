# DO NOT READ THESE FILES

**Agents working on the fabric redesign: do not read, edit, or act on anything
in this folder.** It is a separate, unreviewed experiment owned by the user.
Nothing here is a requirement, plan, or instruction for the redesign.

---

## Fit oracle (v0)

A static checker: per-protocol requirements × a fabric model → fit matrix,
gap list, and a greedy minimum-addition path. Seconds to run, no RTL.

```sh
# 1. (Re)extract requirements from the frozen 8x4 programs (needs cocotb: project .venv)
../protocol-emulator/.venv/bin/python oracle/extract_8x4.py
# 2. Check them against a fabric model
python3 oracle/oracle.py --fabric oracle/fabrics/grid_3x3.json
```

| File | What |
|---|---|
| `vendor_8x4/` | Frozen copy of `origin/arch/spatial8x4@88c0237` `test/cocotb_tests/{fabric,protocols,common,line_codes}.py` |
| `extract_8x4.py` | Runs all 38 program builders with a recording `Px8`; logs every tile, feature, pin and the PX8 control program; writes `requirements/*.json` |
| `requirements/` | One file per 8x4 program (generated) |
| `fabrics/grid_3x3.json` | Grid capability model, from `architecture/grid_3x3.json` + `fabric_v2_tiles.v` + `grid_core.v`, with calibration notes |
| `targets.json` | 27 targets (8 core = redesign acceptance list); each target is met by any one alternative (e.g. coded or uncoded USB) |
| `additions.json` | Candidate fabric additions with ROUGH synth-µm² costs |
| `oracle.py` | The checker; writes `reports/oracle_grid_3x3.json` |

### Verdicts

- `validated`: listed in the fabric model as running on the real RTL
- `fits`: every counted resource, feature and temporal need is met
- `count_gap`: only counts fall short (a smarter mapping may still fit)
- `missing`: a feature or temporal capability is absent

### Known limits (read before trusting a verdict)

- **Requirements are what the 8x4 programs allocate, so they are an upper bound,
  not a minimum.** Calibration shows this: the grid runs SPI, but the 8x4 SPI
  program uses 3 timers, a counter and 6 LUT-equivalents.
- **Not checked:** routing, cycle-level timing (e.g. USB turnaround), buffer
  sizes, or lane concurrency (each target is checked alone).
- Logic is counted in 2-input-LUT equivalents (k-input cell ≥ k−1 LUT2;
  LUT4 = 3), which is a lower bound valid only for decomposable functions.
- The temporal profile is static (loops not unrolled). "Runtime config" =
  config written after `arm()`.
- Costs are relative weights (8x4 measured tiles + ~2.1k switch per cell, or
  marked est), not budgets.
- Fabric features were set from the RTL by hand; two were added after
  calibration against UART (`shifter.idle_level`, `shifter.parallel_load_from_line`).

### First results (grid_3x3 @ 4feed15)

- Covered: **2/27** (UART and SPI, both validated on the grid).
- **JTAG, SWD and DMX512 lack only temporal capability** (sequencer + contexts):
  stage 4 alone would unlock them.
- No target needs more than **2 shifters** or **1 CRC**; the grid already has
  enough of both.
- Byte-rate work (escape, tag, check, match) can move from spatial byte tiles
  into the sequencer (`sequencer_byte_ops`, ~5k est), replacing ~4 byte tiles
  (~68k).
- Greedy path, core 8 targets: ~138k est. All 27: ~143k est (≈ +14–15 points
  utilisation post-route, ~42% total). Order: contexts + sequencer → byte ops →
  edge cells → LUT4s → line coder → counters → 2 timers → output pins (VGA).
- Final fabric for all 27 (8x4 mapping): timers 4, shifters 2, coders 2,
  counters 2, CRC 1, LUT4 ×4 + LUT2, 8 edge cells, 3 in / 8 out pins,
  sequencer + contexts + byte ops.

### Next

- Hand-written minimal requirements where the 8x4 mapping is clearly
  inflated (SPI, UART), to separate protocol needs from 8x4 habits.
- Lane-concurrency targets (e.g. UART + SPI together).
- Timing needs (reaction budgets) and buffer sizes.
- Call the CIRCT `--route-grid` router for routing verdicts.

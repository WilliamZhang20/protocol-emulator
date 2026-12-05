# Matched 3x5 I3C pin result (2026-12-04)

## Corrected generic flex-PE result: all four I3C sequences pass

The earlier flex result below used an outdated full-chip RTL snapshot. Its
`word_network.v` (`2a203562…f685`) omitted the generic `cmp_capture_match` /
`cmp_capture_armed` behavior present in the current shared RTL
(`115d0cd9…30810`). That compare path controls the learned address match used
by the unrelated-address NACK sequence. The earlier failure therefore did not
establish a flex-PE logic-mode regression.

Rebuilt the experiment from the current shared RTL, replaced PE 3 with the
generic timer/logic `tile_flex`, and set its generic mode bit to logic for the
existing 4L/4T compiler image. The standard gate-safe `test_chip` pin test
passed all four I3C sequences through the chip's top-level pins:

- ENTDAA captures all eight identity bytes and assigns dynamic address `0x22`.
- Private write/read passes.
- Repeated-START private read passes.
- An unrelated address is not acknowledged.

The current experiment uses no I3C-specific RTL. `tile_flex` can select either
the timer or logic primitive for a loaded image. This proves RTL pin behavior
for the 4L/4T compiler image on this flex-enabled source. It does **not** prove
gate-level behavior, correct compiler mode-bit generation for all workloads,
area/timing fit, physical routing, or signoff.

- Current flex `mesh.v` SHA-256:
  `5af7a98798b09949ed54e20281c118159bbfe4ffd5cc82ee8032ac0e04f20f11`.
- Current `tile_flex.v` SHA-256:
  `031dc63d47ef1dc4993029b326ef8938840093284477a35c4221728c61c96aa3`.
- Current shared `word_network.v` SHA-256:
  `115d0cd9a2868f20edaf11fde53304aea5867c232971fb82c22387ef08930810`.
- Compiled image `.hex` SHA-256:
  `c5283b048a9325db61862428da5720ec6d9e957c09574a27149644085b82a846`.
- Standard pin-test log SHA-256:
  `9537b2407dad8f0c060759a8bfac21829df9f6ad245cdeaf9b1b3c0b8a67c60f`.
- Simulator: Verilator 5.050; Cocotb 2.0.1; simulation time 1,138,980 ns.

The four test names and their pass results are in the standard RTL log. The
old debug-only failure was reproduced only with the stale word-network copy;
the standard `test_chip` run on the current source passes.

## Historical result: stale-source flex build failed one I3C case

This historical run used the 4L/4T compiler profile and set its generic
logic/timer mode bit at cell 3, config byte 30 (flat bit 1776). Its old P10
snapshot passed ENTDAA (8/8 identity bytes), private write/read, and
repeated-START read, but failed the unrelated-address NACK case. The run used
the stale word-network source identified above and is superseded by the
corrected current-source pass.

The failure reproduced across two images on that same stale RTL snapshot. It
was not a valid comparison to current static 4L/4T RTL because the snapshot
lacked the generic learned-compare update.

- Fresh compiler output `.hex` SHA-256:
  `c5283b048a9325db61862428da5720ec6d9e957c09574a27149644085b82a846`.
- Archived source: [`i3c_sdr_target.spt`](i3c_sdr_target.spt), SHA-256: `147a98c1848a87d31aa8fa6d2c0426ea60c6c5a70441c792fb9d054451c383d7`.
- Compiler checkout HEAD: `f937eb085f54d3f3eaceb57601a1275121643d4f`, dirty worktree. The archived source copy is identical by SHA-256; the wrapper now reads that copy. Set `PROTOCOL_EMULATOR_COMPILER` to select the compiler checkout.
- Fresh compiler output `.mesh.json` SHA-256:
  `bdf5d03756528c15bf2386a947cdb5cbf3c45e7c96843ec6548b17f72a5146ce`.
- Fresh compiler output `.plan.json` SHA-256:
  `0e4b8e22db28b1af8f50160cf991c9f4ee499135d61c898fa7ad1e810527cede`.
- Flex mesh SHA-256:
  `9ec30e7d07a1fd1a08b8833790e1d6740093366729e443015a24dfee39839194`.
- Flex tile SHA-256:
  `031dc63d47ef1dc4993029b326ef8938840093284477a35c4221728c61c96aa3`.
- Current flex test log SHA-256:
  `38faf6d1b724fd4a91af893cefd44cc64393d25f04fdd18eda87bb18503037cf`.
- Flex RTL pin log: [`flex_mode_i3c_pin_test.log`](flex_mode_i3c_pin_test.log).
- Compile wrapper: [`compile_flex_mode_i3c.py`](compile_flex_mode_i3c.py).

## Static 4L/4T profile (historical RTL-only evidence)

The static experimental RTL map is **4 logic / 4 timer-counter / 2 IO / 4 shifter / CRC**,
with the compiler contract `mesh_3x5_sh4tc4lg4_win`. A top-level pin test using
the matching compiled image passes all four I3C cases at 625 kHz:

- ENTDAA transfers all eight identity bytes and assigns dynamic address `0x22`.
- Private write/read passes.
- Repeated-START private read passes.
- An unrelated address is not acknowledged.

Invocation:

```sh
CHIP_CONTRACT=mesh_3x5_sh4tc4lg4_win \
CHIP_COMPILED_DIR=/tmp CHIP_PROGRAM=i3c_sdr_target \
PATH="$PWD/.venv/bin:$PATH" \
make -C test SIM=verilator SIM_BUILD=/tmp/i3c-matched-4logic4timer-sim
```

Cocotb summary: 2/2 tests PASS (the compiled-program wrapper's I3C skip plus
`chip_i3c_sdr_target`), simulation time 1,137,860 ns. The I3C test itself
reports all four named cases passing. This is RTL-only evidence; gate-level I3C
behavior is not established.

## Provenance and correction

- RTL `src/mesh.v` SHA-256: `b7db347a51045584e5bf7733b99283daf5fe05e99d40f359afe4d88645cf5f4a`.
- Original compiler-repository source `examples/fabric/i3c_sdr_target.spt` SHA-256:
  `147a98c1848a87d31aa8fa6d2c0426ea60c6c5a70441c792fb9d054451c383d7`.
- Matching image `.hex` SHA-256:
  `55a7f663eb14c5eb9ca4d8013ddd8bb99cb499b25a59ab07316f5148ddc52d97`.
- Matching image `.mesh.json` SHA-256:
  `9ef82cdd81c85a4dfa27ac6ca30d051eceb7276e95ebb15b3e425760e0ba7dd9`.
- Matching image `.plan.json` SHA-256:
  `7d1f6561323fc33f052318575ac01b16f2f6b77001688dfb49a3e79f614e0bb8`.

The prior report of 5/8 ENTDAA bytes followed by a NACK used the older
`mesh_3x5_sh4tc5_win` image (compiled 2026-12-02), which does not match the
current RTL's 4L/4T resource map. Its later `0x22` NACK is withdrawn as
invalid evidence for the current RTL map. The earlier peer waveform also had
a same-simulator-time SDA release/SCL rise; its timing was corrected to retain
the full 40-cycle SCL low phase while preserving the 625 kHz rate.

## Limits

The 4L/4T mix is an experimental resource trade, not a selected fabric. Its
compiler screen fails the existing named workload set for `spi`,
`usb_device`, and `usb_device_in` because it has only four merged
timer/counter resources. This does not meet the requirement to preserve the
existing workload support. No gate-level I3C result or complete physical
signoff result exists for this exact image/map. The I3C implementation remains
protocol-neutral compiler programming plus generic fabric resources; no
I3C-specific RTL was added.

## 3L/5T fit screen

The exact P10 map does **not** compile this source. The matched 34-workload
screen constructs a compiler contract from P10's row-major map (3 logic, 5
timer-counter, 4 shifter, 2 IO, CRC) and the physical switch windows. Its I3C
row fails with `resources: not enough logic 4 > 3`. The same screen maps P10
at 32/34 overall (29/30 standalone) and the 4L/4T alternative at 30/34 (27/30
standalone). The four-sequence I3C pin pass remains specific to the 4L/4T
image; that map loses SPI and two USB device programs. Full counts, source
hashes, the exact P10 RTL hash, and compiler input provenance are in
[`matched_workload_screen_20261204.json`](matched_workload_screen_20261204.json).

An earlier exploratory compile used `mesh_3x5_A3H_win`, a different 3L/6T/
3-shifter contract, and also reported four logic blocks required. Two temporary
compiler-only transmit-arm rewrites on that A3H contract did not reduce its
logic count; they were not retained and are not P10 evidence. No RTL was
changed. The current compiler does not search alternative source schedules
for the exact P10 target, so the resource failure does not prove every
equivalent generic compiler schedule needs four logic blocks.

The matched screen used the compiler container (`librelane-3.1.0.dev3`) and
CIRCT bridge/runtime under `/scratch/wzhang20/eda`, with compiler checkout at
`f937eb0` (dirty working tree). Its runner and batch script construct the P10
contract and are archived beside the JSON. The source hash is recorded above;
the complete compiler and workload hashes are in the result file. The matched
P10 failure is:

```text
profile: mesh_3x5_P10_sh4tc5_win
i3c_sdr_target: resources: not enough logic 4 > 3
```

The static P10 map alone does not support this image, but the generic-flex
3x5 profile resolves that resource shortfall without I3C-specific RTL: for the
I3C image the compiler sets PE3 to generic logic mode, while other images may
use that same PE as a timer. The completed mode-aware compiler regression and
pin test below supersede the earlier statement that I3C was only demonstrated
on the fixed 4L/4T profile. The static P10 compiler failure remains valid.

## Completed 30-workload generic-flex pin regression

Slurm job 3022126 completed with exit 0 on source commit
`3dda5b8ff7566eab3a546d78ea914f251938604c`. It staged the 30 named images
from the mode-aware `mesh_3x5_flex_pe3_sh4tc5_win` compiler manifest and ran
the shared top-level pin test. All 30 named programs passed, including I3C;
the four I3C sequences passed at pins: ENTDAA, private read/write,
repeated-START read, and unrelated-address NACK. Cocotb summary: 2/2 tests
PASS, 0 failures, 185,450,395 ns simulated. The image was mapped from the
4L/4T requirement profile with `flex_mode: logic`, using PE3 as the fourth
logic resource for that image. This is RTL pin-level evidence only; it does
not establish gate-level I3C behavior, physical feasibility, or signoff.

The raw full log is `/scratch/wzhang20/eda/flex_named_pin_20261204/run/pin.log`
(SHA-256 `9c2f6f4f84ddf3b5813a610b162c7996d01cbd3be8790e225d4988d5335b5757`);
run provenance is in the neighboring `source.sha256`. The matched P10/FLEX
physical comparison and its remaining limitations are in
[`MATCHED_FLEX_PHYSICAL.md`](../../generic_flex_pnr_proxy/MATCHED_FLEX_PHYSICAL.md).

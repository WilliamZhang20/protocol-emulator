# Matched 3x5 I3C pin result (2026-12-04)

## Result

The current RTL map is **4 logic / 4 timer-counter / 2 IO / 4 shifter / CRC**,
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
- I3C source `examples/fabric/i3c_sdr_target.spt` SHA-256:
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

The same source does **not** fit the 3-logic/5-timer-counter P10 contract
(`mesh_3x5_A3H_win`) used by the physical control. A compiler build against
that target reports `resources: not enough logic 4 > 3`. The lowered demand
is 4 logic blocks, 2 counters, and 2 shifters; the target has enough
timer-counter and shifter resources, but is short one logic block. The four
logic blocks are the bus and acknowledge control machines plus two logic
blocks for registered signal expressions.

Two temporary compiler-only rewrites were also mapped against 3L/5T: removing
the separate transmit-arm register and driving the transmit shifter start
directly from `scl.fall && reading && ack.DRIVE`. Both still require 4 logic
blocks. They were not retained because they did not improve fit. No RTL was
changed. This does not prove every equivalent program schedule needs four
logic blocks; the compiler does not currently search alternative source
schedules for this design.

Reproduction used the compiler container (`librelane-3.1.0.dev3`) and CIRCT
bridge/runtime under `/scratch/wzhang20/eda`, with the compiler checkout at
`f937eb0` (dirty working tree). The source hash is recorded above; the target
contract definition was `backend/hardware/targets.py` SHA-256
`1dd9ce7f25fdf41d862bfd52a28bf1f7fa8fd823f9118922d6acac1c491d1895`. Result:

```text
python3 backend/build.py mesh_3x5_A3H_win \
  examples/fabric/i3c_sdr_target.spt /tmp/i3c_a3h_current
error: resources: not enough logic 4 > 3
```

Therefore I3C is demonstrated only on the experimental 4L/4T profile. It is
not yet supported by the viable 3L/5T fabric, and that gap remains open for a
generic compiler/resource-mapping improvement or a Pareto-reviewed resource
change.

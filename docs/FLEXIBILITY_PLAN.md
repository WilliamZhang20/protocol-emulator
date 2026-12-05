# Goal 2: protocol flexibility, host and chip together (2026-12-05)

Shuttle deadline **2027-01-01**. RTL freeze **2026-12-19** (two full
sign-off cycles of margin).

## 1. The workload, at the right level

A protocol function is supported by the *system* (host + chip) at a rate
when every **reaction loop** (pin event, decision, pin action) whose
deadline is shorter than the host's reaction time *L* closes on the chip,
and the wires those loops touch fit the chip's pads. Everything else stays
with the host: the host bit-bangs it, through the chip or on its own GPIO.
Turing completeness is never the limit (the host computes anything);
**latency is**.

`tools/coverage/deadlines.py` encodes 32 functions at 63 standard rates
(deadlines from the specs), three host classes, the chip's limits (50 MHz,
2-flop pin synchroniser, 4 driven pads) and the evidence on candidate 4.

Results (L: link-speed host 0.6 us, MCU in C 2 us, MicroPython 200 us; all
three estimates, to be measured):

| class | link-speed | MCU C | MicroPython |
|---|---|---|---|
| host alone | 23 | 14 | 1 |
| chip, demonstrated | 12 | 13 | 20 |
| chip, same primitives as a demonstrated program | 10 | 12 | 15 |
| chip, not yet demonstrated | 8 | 14 | 17 |
| needs extra input pins | 1 | 1 | 1 |
| needs more driven pads | 2 | 2 | 2 |
| beyond the 50 MHz clock | 14 | 14 | 14 |

What it says:

1. **Pins are not the binding limit.** The fabric drives 4 pads (2 io
   cells x pad A/B), so freeing more TT pins (narrow host link) adds inputs
   only: one function (4-bit SD read). Dropped.
2. **Most chip work is not reactive.** 27 of the chip-needing
   function-rates need only precise timing: generic *playback* of
   host-prepared levels and *oversampled capture* through the SRAM streams.
   Their limit is stream bandwidth, not fabric expressiveness.
3. **A handful of reactive cores carry the rest:**

   | core | users | candidate 4 |
   |---|---|---|
   | shift out on an external clock | SPI target, JTAG TAP, I3C, PS/2 | demonstrated |
   | decide on a received byte | I2C/I3C target address | demonstrated |
   | prepared reply after packet end | USB device | demonstrated |
   | wait on / abort on a level | I2C controller, PS/2 | demonstrated |
   | check on the fly, answer next bit | CAN ACK / error | same primitives (check_crc) |
   | **hold a line on an edge** (until released / timed, bit-dependent) | I2C stretching, 1-Wire target, CEC ACK | **untested** |
   | **arbitration**: compare own bit with the bus, drop out | CAN, I3C ENTDAA, multi-controller I2C | **untested** (the I3C program does not arbitrate; its 5-of-8-byte stop is a different bug) |

4. **14 function-rates are clock-bound** (SPI > 6.25 MHz, SPI target and
   JTAG TAP > ~4 MHz, I3C 12.5 MHz, UART 3 MBd at 50 MHz, USB FS needs 48
   MHz). No small RTL change moves them: next chip.

## 2. RTL path to maximal flexibility

Rule: an RTL change is justified by a **core** or a **host-latency**
gain the model quantifies, never by one benchmark.

### Tier A: this tapeout, no RTL (now to Dec 12)

- A0 **Pin the compiler to candidate 4.** The compiler working tree has
  drifted (its contract list no longer has `mesh_3x5_sh4tc5_win`; the
  uncommitted `mesh_3x5_sh4tc4lg4_win` changes cell 3). Commit a contract
  matching the RTL so every image is reproducible.
- A1 Generic playback and capture programs (waveform out, logic-analyser
  in) with their bandwidth limits measured.
- A2 Bit-bang floor with today's hardware: logic-cell host flags drive a
  pad; `seen` flags read a pin.
- A3 Tests of the two untested cores: I2C target with stretching, 1-Wire
  target (hold), CAN and I3C ENTDAA (arbitration). HDLC (flag framing,
  zero-bit unstuffing, a frame that ends mid-word).

### Tier B: this tapeout, one RTL window (Dec 12 to Dec 19, one sign-off run)

| change | trigger | cost |
|---|---|---|
| B1 **bit-bang ops** on the unused host opcodes 6/7: read live pins in one command; set per-pad host overrides in one command | default: cuts host L ~2.5x (MCU class: host-alone 14 -> 21 function-rates) and frees the logic cell A2 spends; matters most for a wire shared by chip reflex and host | host_interface + top pad mux; no fabric change |
| B2 arbitration in the shifter (compare out with the pin at sample, release on loss) | only if A3's arbitration programs need hardware | one PE type |
| B3 word retract (a framing end that discards a started word) | only if HDLC fails | shifter |
| B4 reflex hold | only if A3 cannot express it | io/logic |

All Tier B edits land together, then the full goal-1 gate: CI gds +
precheck + gl_test, `tools/sta` run/sweep/audit/IR, before arch/spatial
moves.

### Tier C: next chip

Faster pin path and clock (the 14 clock-bound rows), more driven pads,
timers (the binding resource in multi-protocol mixes: 601 of 651 mapping
failures), and goal 3's structural steps.

## 3. Held-out benchmarks and metrics

Benchmarks (each with a peer written from the spec, not from the program;
no hardware tuned to one benchmark):

| benchmark | exercises |
|---|---|
| SPI controller, all modes | playback/capture, own clock |
| SPI target | shift out on an external clock |
| I2C target with clock stretching | reflex hold + host-paced decisions |
| USB low-speed encode/decode | NRZI, bit stuffing, prepared reply |
| CAN frame processing | stuffing, CRC15, ACK slot, arbitration |
| HDLC streaming | flags, zero-bit unstuffing, flag-delimited frames, back-to-back |
| simultaneous protocols | UART+SPI, I2C+UART, SPI+CAN, 2xUART+SPI: binding resource |

Metrics, per benchmark:

| metric | how |
|---|---|
| max line rate | shrink the bit time until the pin test fails (RTL sim); the image's per-program STA (`sweep.sh`) must stay positive |
| worst-case reaction latency | analytic bound from the compiled image (synchroniser, event register, routed hops, PE, pad), checked against the largest event-to-pad time seen in simulation; clocks and ns |
| supported concurrency | most simultaneous instances of the benchmark, and which mixes fit; the binding resource |
| area-normalised throughput | payload bit/s per mm2: of the die core, and of the tiles used (cell areas per tile from the final DEF) |
| energy per bit | gate-level simulation with VCD, OpenSTA `read_vcd` + `report_power` on the signed-off netlist and parasitics (typical corner); (power x time) / payload bits, dynamic and leakage reported apart |

Host-alone rows of the model are the reference: the chip's value is the
region where a host alone misses deadlines.

## 4. How the goals combine

- Goals 1 and 2 share the one RTL window: every goal-2 RTL change is
  batched into a single sign-off run.
- Goal 3 step 1 (configuration as a chain) is the structural cure for the
  config-bus problems goal 1 patched (host clear while running, fanout on
  the config nets, the hold/gating exceptions). If the CI run of f97467f
  signs off clean, it adds no tapeout value and costs a re-sign-off of
  every tile: next chip. If that run shows new config-net findings, the
  chain replaces further patches and takes the RTL window.
- Goal 3's measurements start now: the benchmarks' area and energy numbers
  per tile are its baseline.

## 5. Schedule

| when | what |
|---|---|
| Dec 5 | goal 1 release (CI + local sign-off); this plan |
| Dec 6-8 | A0 compiler pin; A3 core tests; host L measured in simulation |
| Dec 8-11 | A1/A2; benchmarks and metrics on candidate 4 |
| Dec 12 | Tier B decision |
| Dec 12-19 | Tier B RTL, one sign-off run (second if needed) |
| Dec 19 | RTL freeze |
| Dec 20-31 | precheck on the submission commit, submit |

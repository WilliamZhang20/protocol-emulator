# GRID15 sequencer candidates

The production chip uses three logic PEs, seven timers and five shifters.
Both candidates reuse the logic RTL. The default gives all eleven Q sites
the same implementation. The compact target specializes ten sites.
The grid shows logical switch positions. CRC taps stay at switches 3 and 7.

```text
 L0    Q5    L1    Q4    Q10
 Q8    Q12   Q3    Q9    Q13
 Q6    Q7    L2    Q11   L14
```

## Compact target

The uniform chip pays for eleven full-width framed datapaths, eleven live
timer/counter paths and six sink selectors per Q. Sharing SRAM adapters
removed replicated queues but left these costs at every site. The compact
target uses the following [capabilities](capabilities.py) in RTL and placement.

| Q sites | Capability |
| --- | --- |
| 3, 4, 8, 11, 12 | 16-bit timer or counter with live limit writes |
| 5 | Full timer or framed serial operation, 16-bit pacing intervals |
| 6, 7, 9, 10, 13 | Framed serial with 8-bit first and period intervals |

Serial payload and frame width remain writable. Q5 handles the bridge.
All eleven arbitrary serial rotations require the uniform chip. Compact
placement rejects a role mismatch or an interval that would truncate.
The mapper records timer and serial placement under `sequencer` in the
mesh JSON and keeps the original chip parameters under `source_params`.
The native compiler still places for the original GRID15 first. The
compact pass can reject a placement even if another native seed would fit.

Using the flattened SG13 flow below, the original chip mapped to 465,772
µm² and compact to 450,141 µm² (3.36% smaller). Relative to the uniform
554,812 µm² this saves 18.87%. The separate LibreLane synthesis reported
470,171 µm² for compact. The uniform physical results below do not apply
to compact. The 84 compact timing cases each constrain 3,449 latches.

Run from this directory with the replay environment described below.

```sh
root=$(git rev-parse --show-toplevel)
out=$root/build/compact-chip
fixtures=$root/experiments/grid_fabric/reorg/grid15
python3 uniform.py "$out" --compact
python3 migrate.py --corpus "$IMAGES" "$out" "$fixtures/compiled_sw" "$fixtures/compiled_nibble_sw"
python3 -m unittest test_grid test_uniform test_local test_domains test_compact
python3 "$out/tools/precommit_sim.py" --jobs 6
python3 replay_extra.py "$out"
# Compile standalone .spt sources into a fresh directory.
python3 compile_compact.py --frontend "$SPATIAL_FRONTEND" "$out/examples" "$COMPILER_ROOT/examples/spi.spt"
CHIP_COMPILED="$out/examples" python3 "$out/tools/precommit_sim.py"
```

For a physical run tagged `cost`, run `python3 timing_cases.py "$out" "$physical"`
after synthesis. Run `bash extracted.sh "$physical"` after extraction with
the [STA environment](../../../tools/sta/run.sh). Missing SPEF or incomplete
reports fail the sweep. Check the unconstrained run and physical verification
separately before promotion.

## Data movement

```text
 pad via fabric -> Q working word -> pending beat -> nearby adapter -> SRAM writer
 pad via fabric <- Q serializer   <-                nearby adapter <- SRAM reader
                     ^
              local tick or fabric event
```

Each Q publishes either timer outputs or serial outputs. Its 16-bit
countdown can pace its own serializer while shifting. A separate timer
output requires another site. The mapper precomputes phase thresholds.
Resync supports unbounded correction with first and period + phase each
at most 255. The three USB device images use this mode. Bounded slew is
unsupported. Payload, frame length and timer limit stay writable at run
time. The remaining format controls are static. Freezing frame length
broke JTAG and SWD, so the smaller static-only version was removed.

| Stream endpoint | Adapter at | Eligible sites |
| --- | --- | --- |
| 6 | Q6 | Q6, Q8 |
| 7 | Q12 | Q7, Q12, Q5 |
| 9 | Q9 | Q9, Q3, Q11 |
| 10 | Q10 | Q10, Q4 |
| 13 | Q13 | Q13 |

Each adapter selects one RX and one TX independently. Q7 can receive
while Q5 transmits. Two simultaneous receivers in that group need a
different placement. [The layout check](clusters.py) limits each
attachment to one grid hop. Existing shared memory and control nets
still cross the chip. The physical comparison below measures the resulting placement.

Five adapters each retain one fallback RX byte and a held TX slot.
This removes eleven two-byte host queues and eleven held TX slots from
the PEs. Working words and pending beats still absorb the immediate
handshake. Two SRAM writers and two readers serve the whole chip.

Production [page allocation](../../../tools/rx_pages.py) splits the
secondary writer's 512 bytes into 1536–1791 and 1792–2047 for eligible
raw streams. Counts are cumulative per stream per test. A test plan
cannot guarantee a bound on an external sender. Keep the host path for
unbounded traffic or a conflicting allocation. Three full-duplex UARTs
use the primary RX writer and both pages. The third TX still uses host
service because both readers are occupied.

## Two memory domains

```text
 SRAM0 + read/write 0  <--- spill --->  SRAM1 + read/write 1
         |                                     |
   west A6 A7          <--- bytes --->   east A9 A10 A13
```

[Domain memory](domain_memory.v) preserves the 2 KiB host address space.
Bit 9 picks the bank and bits 10 and 8–0 pick the row. The first 512 bytes
of each 1 KiB region sit beside DMA pair 0 and the second 512 beside pair 1.
Thus 0–511 and 1024–1535 are west, 512–1023 and 1536–2047 east. Long
streams can cross a bank boundary. Each bank arbitrates between the host,
a local reader, a local writer and one shared remote request. Remote reads
and writes alternate when both wait. The two page sources share one data
lane using the page arbiter's one-hot grant.

[Placement](locality.py) minimizes remote endpoints, then moves as few
sites as possible. It tries up to eight improving permutations, checking
adapter conflicts and routing legality. A timeout retains a legal placement.
The pass updates host parameter targets and flag polling, including timer
exchanges made during routing. Hardware-specific dynamic capture and split
driver modes are excluded from this permutation search.

The standard 84 images went from 78 remote DMA endpoints to 2 of 164.
Both are USB device-IN RX. The 11 triple-UART images went from 44 to 0
of 55. The burst replay went from 4 to 0 of 5. These count configured
attachments. Bytes transferred and spills across address boundaries are
separate metrics. The full 1,354-image audit tests encoding before this
metadata-dependent placement pass.

The design borrows placement and legalization from [Stanford AHA](https://stanfordaha.github.io/CGRAFlowDoc/pnr/placement.html),
joint compute and memory resource accounting from [Plasticine](https://web.stanford.edu/class/cs114/readings/CS114_Kunle_Olukotun.pdf#page=7)
and routing feedback from [CMU PipeRench](https://www.cs.cmu.edu/~seth/papers/cadambi-iccd00.pdf#page=4).
Protocol timing rules out inserting extra cycles on arbitrary signal paths.

## CRC and physical comparison

Both CRCs consume their own switch source bundle and inject results there.
The old diagonal SB11 tap is gone. SB6 can turn northbound arrivals onto
its three eastbound tracks. This preserves simultaneous Ethernet signals.
After placement, the router shortens CRC control paths over available
tracks. The USB device-IN restart path now reaches SB7 from SB13 through
SB12, removing the detour through SB11 and SB6.

| Same uniform Q grid | Previous | Local domains |
| --- | ---: | ---: |
| Main CRC to SB7 (µm) | 938.6 | 80.3 |
| Auxiliary CRC to SB3 (µm) | 408.5 | 71.1 |
| LibreLane synthesis cell area (µm²) | 573,870 | 572,544 |
| Global routing overflow | 86 | 0 |
| Global wirelength (mm) | 3,793.6 | 3,857.8 |

Distances are Euclidean distances between named register and switch latch
centroids in the global-route DEF. Total wirelength rose 1.7%. The baseline
remained congested. These runs use the same physical template and slot
ordering. The two SRAM macros stay fixed at the edges. The CRCs and adapters
get register placement guides relative to the actual switch slots.
Both supply nets passed the global-route connectivity check.

At a 20 ns clock the initial configuration-aware sweep found hold violations
and a slow USB device-IN path. OpenROAD inserted 73 hold buffers in a
diagnostic incremental repair. The shorter CRC path removed the remaining
USB setup failure. Replaying all 84 final images with 3,803 configuration
latches constrained per image gave worst setup +1.5572 ns and worst hold
+0.0082 ns across three corners. This uses estimated global-route parasitics
and propagated clocks. The hold margin is narrow. Unconstrained paths still
fail. Detailed routing, extracted timing and signoff remain outstanding.

[Physical preparation](floorplan.py) takes the generated chip, a GRID15
LibreLane run template and a fresh build directory. Use the generated
word_plugins and src/run.json together. [Measurement](measure_locality.py)
takes a global-route DEF. [Timing cases](timing_cases.py) takes the generated
chip and physical run, maps the synthesized latches and emits one Tcl file
per image for the pin study's replay.tcl.

The memory proof covers grant exclusivity, read tags and a maximum of
eight clocks to service a held request with stable bank selection. The
testbench checks contents across 2,048 addresses and 20,000 contention
cycles. Neither constitutes a full-chip proof.

## Evidence and limits

| Whole-chip mapping | Standard-cell area (µm²) |
| --- | ---: |
| Original working tree | 465,772 |
| Full uniform prototype | 692,842 |
| Local adapters with shared banks | 555,364 |
| Two domains and switch-local CRCs | 554,812 |

Yosys with the SG13 typical 1.20 V, 25 °C library and the same flattened
[map_chip flow](../../switch_grid/pe_area/feedback.py) excludes SRAM macros.
The retained design saves 19.9% over the full prototype and costs 19.1%
over the original. These numbers give no timing or routability guarantee.

All 1,354 available mapped images encoded. Of these, 1,050 had no host
RX. Recompiling the other 304 reproduced their original vectors exactly.
303 could move to pages and re-encode. Four-lane SD retained host RX.
This audit checks configuration compatibility. All 84 RTL pin cases passed,
including both long Ethernet restart tests. Eleven triple-UART cases, a
burst replay and eleven placement rotations passed as well. The production
compiler regenerated all 84 original fixtures byte for byte with the page
checks enabled. The counter and clock proofs cover their respective blocks
under the assumptions in the harnesses.

Migration rewrites existing static placements, including timer relocation
for congested images. The old placement metadata cannot describe the
result. Before switching production, integrate native placement and
capability checks, regenerate metadata, verify host access to relocated
sites, close the area gap and run physical signoff.

## Replay

Run here with the repository environment, Z3, Verilator and SymbiYosys.
Use a fresh output directory. IMAGES is the mapped corpus. TRIPLES and
BURST are the original page-backed fixture directories. Omit those inputs
and their corresponding commands for a standard pin replay.

```sh
unset CHIP_COMPILED CHIP_CONTRACT
root=$(git rev-parse --show-toplevel)
out=$root/build/seq-run
fixtures=$root/experiments/grid_fabric/reorg/grid15
python3 -m unittest test_grid test_uniform test_local test_domains
(cd "$root" && python3 -m unittest test.test_rx_pages)
sby -f -d "$root/build/seq-domain" domain.sby
iverilog -g2012 -s domain_memory_tb -o "$root/build/bank.vvp" domain_memory_tb.sv domain_memory.v \
    "$root"/src/{stream_bank,sram_wrapper,sram_pin_ff,sram_pin_buf,sram_pin_dly}.v "$root"/test/models/*.v
vvp "$root/build/bank.vvp"
sby -f -d "$root/build/seq-clock" clock.sby
sby -f -d "$root/build/seq-counter" counter.sby
python3 uniform.py "$out"
python3 migrate.py --corpus "$IMAGES" "$out" "$fixtures/compiled_sw" \
    "$fixtures/compiled_nibble_sw" "$TRIPLES" "$BURST"
python3 "$out/tools/precommit_sim.py" --jobs 10
python3 replay_extra.py "$out"
CHIP_COMPILED="$out/$(basename "$TRIPLES")" python3 "$out/tools/precommit_sim.py" --jobs 3
python3 rotate.py "$out" "$BURST"
python3 audit_sram.py "$CENSUS" "$IMAGES" "$COMPILER_ROOT"
```

## Industry comparisons

* [Versal XPHY](https://docs.amd.com/r/en-US/am010-versal-selectio/XPHY-Nibble)
  groups six serializer/deserializer slices. [Versal AI Engine](https://docs.amd.com/r/en-US/am009-versal-ai-engine/AI-Engine-Interfaces)
  exposes neighboring memory modules. Here locality applies to adapter
  selection only. The SRAM banks remain shared.
* [NXP FlexIO](https://www.nxp.com/docs/en/application-note/AN5313.pdf#page=3)
  assigns timers to shifters. [XMOS ports](https://www.xmos.com/download/XS1-Ports-Specification%281_02%29.pdf#page=20)
  use clock blocks and buffered ports. A local countdown avoids a global
  timer selector while fabric events still allow shared pacing.
* [RP2040 PIO](https://www.raspberrypi.com/documentation/pico-sdk/hardware.html)
  combines shift registers, clock division and FIFOs. Our queue depth
  lives in SRAM wherever the stream allocation permits it.
* [TI PRU-ICSS SPI](https://www.ti.com/lit/ug/tidua38a/tidua38a.pdf#page=14)
  illustrates direct register I/O. We retain a short path for reactive
  pin actions without a memory round trip.

## Recheck area

Set LIBERTY to the SG13 typical standard-cell library and use the output
directory from the replay above. This writes the synthesis log there.

```sh
python3 - "$out" "$LIBERTY" <<'PY'
from paths import ROOT
from pathlib import Path
import sys
sys.path.insert(0, str(ROOT / 'experiments/switch_grid/pe_area'))
import feedback
feedback.ROOT = feedback.WORK = Path(sys.argv[1]).resolve()
print(feedback.map_chip('local', Path(sys.argv[2]).resolve()))
PY
```

## Compact physical comparison

The optional `floorplan.py --lean CHIP TEMPLATE OUT` profile reduces setup
and hold repair margins, limits the fraction of setup endpoints repaired
and increases the wire length threshold. It preserves the clock, PDK, SDCs
and routing layers. Both runs below used the same synthesized netlist.
At the first global route, before post-route repair, the results were

| Metric | Default | Lean |
| --- | ---: | ---: |
| Timing repair buffers (µm²) | 120,081 | 75,982 |
| Total instance area including SRAM (µm²) | 704,278 | 660,303 |
| Global routing overflow | 35 | 8 |
| Worst configured setup (ns) | +3.5948 | +2.2748 |
| Worst configured hold (ns) | +0.1273 | +0.0476 |

Each column covers 84 configured images across three corners at 20 ns,
using propagated clocks and estimated parasitics. Lean trades some of the
timing margin for 43,975 µm² less instance area. Neither column establishes
detailed routing or extracted timing closure.

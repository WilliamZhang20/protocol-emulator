# Sharing SRAM between protocol streams

**Keep bit timing local and put burst storage in SRAM.** The measured limit
for three fast UART receivers was access to a writer. The SRAM banks have
enough service capacity for this traffic. Prefer separate receive regions for
sustained streams. Use a tagged log when variable stream count and status
matter more than capacity. The two-page option is now integrated. The tagged log remains experimental.

## Linear mode (page mask zero)

```
                  Bit timing and framing in the fabric
                               |
                      completed RX byte
                               |
                 shifter pending byte + status
                               |
           +-------------------+---------------------+
           |                   |                     |
     Primary source      Secondary source       Other receivers
     word operations     bytes only             2 bytes per shifter
     packet status             |                     |
           |                   |                 host polling
     writer FIFO (2)     writer FIFO (2)
           |                   |
           +-------------------+----- two readers and host
                               |
                 round-robin arbiter per bank
                      /                 \
              1,024 bytes             1,024 bytes
```

- [Mesh](../../../src/mesh.v) selects one shifter per direction per DMA
  port for a configuration. The bit switches carry events and control.
  Payloads have a separate path. The local host FIFO is bypassed for DMA.
- [Shifter](../../../src/shifter_pe.v) holds a completed byte until granted.
  Another arrival without a grant can overwrite it and set overrun. SRAM
  can absorb a host delay only after a byte reaches the memory system.
- [Memory](../../../src/stream_memory.v) routes five clients to two
  [banks](../../../src/stream_bank.v). A bank accepts one operation per
  enabled clock and returns read data two clocks after acceptance. With
  five continuously requesting clients at one bank, a client gets one
  turn per five enabled clocks. A host bank change pauses both banks
  for a clock. Unbounded pauses invalidate a wall-clock service bound.
- [Stream control](../../../src/mesh_soc.v) uses address ranges per transfer.
  Both readers have two credits. The primary has another two-entry timing
  buffer before the word network, packet replay and a region reservation.
  Preserve these when changing RX. The primary writer tracks packet ends
  separately. The secondary is byte-only.
- A normal dual-stream layout has TX at 0–511 and 512–1023, RX at
  1024–1535 and 1536–2047. A reader can later use received data if firmware
  coordinates buffer ownership. There is no automatic forwarding or
  general PE load/store interface.

## Corpus pressure

[census.py](census.py) checked both metadata and encoded selectors in
1,354 mapped images of 1,376. There were 303 images with one polled RX,
one with two, and 300 with one host-fed TX. Both endpoints in the relevant
direction were already assigned in every fallback case. The new five-bit
mask at byte 329 was clear in all those images. These are counts of
compiled programs, heavily weighted toward generated combinations.
They do not establish traffic frequency or prove all can migrate.

## Two secondary writer designs

Both leave the primary path intact, use the existing fifth bank client,
and preserve linear writer operation with a zero mask. Firmware in these
experiments is a pin-level host driver. The adapter edits copies of image,
load sequence and stream metadata. The chip image builder now binds eligible bounded test programs to pages. External compiler clients must explicitly encode the page mask.

```
                                      +-- Writer 1 --> SRAM 1024..1535
   UART A ----- primary word path ----+
   UART B --+                         +-- B page ----> SRAM 1536..1791
            +-- shared bank client ---|
   UART C --+                         +-- C page ----> SRAM 1792..2047
```

**[Pages](../../../src/page_rx.v)** use two committed counters and one registered
request. Arbitration skips full pages. A stalled request holds its address
and value. The same page cannot issue on its own commit cycle, so single
stream peak rate is one byte per two clocks. Different pages may alternate
every clock. The host enables the 1536/512 window, reads counts at control
offsets 0x50–53 and fetches only the desired bytes. Page zero uses the old
secondary receiver, page one the extra receiver. Each has 256 bytes, even
if the other is empty. This prototype captures raw bytes only and uses
page counts instead of the linear writer's active/done bits. Production stops admission on run deassertion and drains the outstanding write. Hold resets the counts. A page cannot recycle during a run.

**[Tagged log](shared_rx.sv)** round-robins selected shifters into the
existing writer. Each record has an error/EOP/source byte followed by its
payload. The host reads only complete pairs up to the committed count and
demultiplexes them. A 512-byte region stores 256 payload bytes shared in
any proportion. All five shifters are selectable, with primary priority.
The scheduler may hold one further uncommitted record when the writer
fills. A grant is not proof of persistence. Use even-sized windows, stop
before overflow and drain before reset. It does not implement per-source
packet policy or autonomous recycling.

## Measurements

Whole-chip flattened SG13CMOS5L typical cell area. Each experimental row
includes the same [selectable timer-site transmitter](../FRONTIER.md)
needed to drive three UARTs. Compare the memory delta against that row.
Synthesis jobs 3218113, 3218106, 3218117, 3218368, 3218375 and 3218381.
No place-and-route, power, clock tree or timing claims.

| Hardware | Host RX depth | Mapped µm² | Delta vs TX prototype |
|---|---:|---:|---:|
| Production | 2 | 457,273 | — |
| TX prototype | 2 | 459,877 | — |
| TX plus H9 queue | 4 at H9 | 461,934 | +0.45% |
| Tagged log | 2 | 462,563 | +0.58% |
| Two pages | 2 | 465,624 | +1.25% |
| Tagged log | 1 | 457,668 | −0.48% |
| Two pages | 1 | 459,912 | +0.01% |
| Tagged log, host path removed | 0 | 453,409 | −1.41% |

The 35 µm² difference between the TX prototype and one-entry pages is
within synthesis variation. Removing the host path breaks compatibility
and is an area control only.

**Pin tests.** Both two-entry variants passed 52 regular and 28 split-pad
regressions, all 11 triple-UART cases and six existing programs migrated
from polling. The precommit runner excludes ethernet_tx_coded,
i3c_sdr_target and streams_rx2_32_fast12. The separate long tests randomized
all three incoming byte streams at 16 clocks per bit while preserving the
four-byte TX checks. They passed at 128 bytes per receiver for the log
and 256 per receiver for pages. The baseline two-entry design overran with
just four bytes per receiver. The one-entry variants also passed the 11
new cases, 79 of 80 unchanged images and all six migrated programs. Both overran on the old image of
combo_spi1h8_srx16_srx16. Rebinding it to SRAM fixed the failure.
The shared paths use the same bank count and require no extra physical
memory port.

**Contention.** [memory_tb.sv](memory_tb.sv) drives synchronized pairs
of byte arrivals with a single pending byte per source. Real bank RTL,
registered pin wrappers, functional SRAM models, and the production reader
check ordered readback. Rival clients are synthetic continuously asserted
requests. The gap test disables memory for one clock in 16. These are
stress patterns, not predictions of the actual host's traffic.

| Other traffic | Smallest passing interval tested per RX, log | Pages |
|---|---:|---:|
| None | 4 clocks | 4 clocks |
| One same-bank rival | 8 | 4 |
| Three rivals on opposite bank | 4 | 4 |
| Four same-bank rivals | 20 | 10 |
| Four same-bank rivals and periodic gaps | 24 | 16 |

55 of 66 RX trials wrote and read back all 512 bytes. Eleven overload
trials counted missed arrivals. Under four rivals and no gaps the shared
port can write one byte per five clocks. Two synchronized receivers
therefore need ten clocks per pair, or twenty with tags. At 16 clocks per
byte the log missed 49 of 256 arrivals and pages missed none. At 160
clocks per byte both passed. The original test's 16 clocks were **per
bit**, giving 160 or 176 clocks per UART frame. This is substantial service
margin for that workload. The two formats were run to equal physical
capacity, so the page trials carry twice as many payloads.

**TX.** [read_service_tb.sv](read_service_tb.sv) verifies 256 ordered
bytes per trial across 32 read scenarios. It times the reader before
the shifter with the first deadline set by first availability. First
availability took three clocks idle, four with the tested same-bank
contention and five with the periodic gap. A two-clock consumption
interval passed idle within a bank but missed once crossing banks as
outstanding reads drained. Under four same-bank rivals five clocks
passed without gaps, then missed 17 deadlines with gaps. Six passed
with gaps. Payload order survived all misses because the test consumer
waits. A physical serial link may instead underrun. Prefetch before
launch and keep fast transfers within a bank where possible.

**Formal scope.** ABC PDR proved both [two-source](memory_properties.sv)
and [five-source](log_properties.sv) properties with arbitrary stalls.
Checks include one-hot grants, stable pending writes, tag/payload
association, per-page bounds and committed-count updates. A persistent
log requester can be skipped for at most four other grants. This bounds
grant order, not elapsed time. These are scheduler proofs, not full-chip
proofs of pin traffic, DMA region ownership or host behavior.

## Decision

Prioritize two independent pages on the secondary port. Keep the existing
two-entry fallback while supporting old images. Shrinking to one is
attractive only after compiler migration and a wider workload replay.
The five-source log is useful for sparse events, uneven traffic or a fourth
receiver. Avoid duplicating a large FIFO at each new serial PE.

The next production gate is ownership and overflow handling. Expose sticky
per-channel loss, support drain and rearm, and trial two alternating pages
or circular buffers with producer/consumer indices. Enforce disjoint
regions including replay reservations. Reject mappings whose worst service
gap exceeds the source deadline unless the wire supports backpressure.
A finite buffer cannot fix sustained host throughput below ingress.
Measure TX sharing separately before changing the primary response path.

## Reproduce inside the chip checkout

Run in this directory with the chip tool environment enabled. CASES is
the existing triple-UART fixture directory from the TX experiment and
REGULAR and SPLIT are existing compiled image directories. Use absolute
paths and fresh destinations. Only the in-repo build tree receives outputs.

```sh
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="..:${PYTHONPATH:-}"
out="$(realpath ../../..)/build/memory-study"
mkdir -p "$out"
export TMPDIR="$out"
bash memory_sweep.sh
sby -f --prefix "$out/check" memory.sby
python3 census.py "$CENSUS_JSON" "$PROOF_DIR"
python3 memory_overlay.py "$out/page" "$CASES" --pages
python3 memory_overlay.py "$out/chip" "$CASES"
python3 migrate_rx.py "$REGULAR" "$out/remapped" --pages
python3 memory_burst.py "$out/page/compiled" "$out/long" 256
python3 queue_cost.py "$out/page" "$out/page_one" 1
for version in page page_one; do
  sim="$out/$version"
  make -C "$sim/test" SIM=verilator sim_build/rtl_grid15_cascade/Vtop
  for images in "$out/page/compiled" "$REGULAR" "$SPLIT" "$out/remapped" "$out/long"; do
    CHIP_COMPILED="$images" python3 "$sim/tools/precommit_sim.py" --jobs 6
  done
done
```

For log fixtures omit --pages from migration and use 128 for the long
test. Use the same whole-chip map_chip procedure as the TX experiment.

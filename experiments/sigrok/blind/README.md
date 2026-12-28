# GRID12 protocol trials

[Results and image hashes](results.csv) cover 4,160 cases on 13 programs for
11 protocols. Every RTL capture matched the corresponding mapped simulation.
One case per program also matched in a four-state simulator. These are digital
component tests. No physical devices or post-route delays were involved.

## Scope

The first eight rows are the unmodified draw from the [screened pool](../pool.csv).
[run.py](run.py) seeds Python 3.12 Random with the frozen RTL commit
`23f0546d585ab0db6e00830f1ada5c94784cbce7` and samples two entries per class
in CSV order. The seed was known when testing started. Programs were developed
and debugged against the draw. The last five rows are explicit extensions.
All 13 compiled with spatial `dcb4a14b2d0f4ceed972b91dc18e3b1b1b112773`
and the existing GRID12 lowering pass. Neither compiler nor RTL needed edits.

| Trial | Chip MHz | Hardware work | Host contribution and limits |
|---|---:|---|---|
| AM230x | 1 | Request edge, reply, data-dependent pulse widths | Peer requests a reading. Host supplies four bytes and checksum. |
| Wiegand | 1 | Routes each bit to D0 or D1 and times open-drain pulses | Raw 32-bit words, no credential format or parity check |
| SDA2506 | 1 | Clock, data and CE pulse | Host packs an erase address. No EEPROM response. |
| I²S | 50 | Bit clock, word select and serialization | One leading zero word and four 16-bit samples per burst |
| Miller | 10 | Previous-bit history and transition scheduling | Host supplies guard bits around 24 random bits |
| DALI | 1 | Start, Manchester encoding and idle | Single backward reply byte, no forward transaction |
| Maple Bus | 50 | Two synchronized shifters and SRAM readers | Host builds both line patterns and XOR checksum. No turnaround. |
| Commodore IEC | 1 | Clock and LSB-first data, ready sequence | Single byte, no independent listener handshake |
| Qi TX | 1 | Differential biphase transitions | Host supplies preamble, start/stop, parity and packet checksum |
| HDMI-CEC | 1 | Open-drain start and pulse timing for header, EOM and ACK slot | Eight header choices with a fixed trailer. No receiver ACK or arbitration. |
| Native SD CMD17 | 50 | Clock, serialization, CRC7 and end bit | Only five command bytes supplied. No card response. |
| Qi RX | 1 | Boundary recovery, midpoint detection, bit strobe and reacquisition | External peer supplies jittered edges. Host checks decoded bits. |
| Native SD DAT[3:0] | 50 | Four synchronous captures, two SRAM writes and two mailboxes | One byte per lane. No block framing or CRC16. |

The SD command program uses a seven-bit feedback register in logic PEs.
The dedicated checksum engine is unused here. The Qi receiver starts a
375-cycle guard at each boundary. An edge inside that interval denotes a
one. A second timer clears lock after silence. The host supplies no sampling
clock. The AM230x program gates the pending long timer with the low phase
so an old expiry cannot consume the next bit.

## Checks

For each program, indices 0–255 randomize payloads or timing with replacement.
For indices 256–319 the eleven transmit programs reset and reload during a
prior transaction, then check a new transfer. Only the retry is graded.
Qi RX gets an incomplete preamble, silence and a fresh packet without reset.
It varies the nominal half period from 230 to 270 µs and adds up to ±5 µs
per interval. SD DAT varies the clock half period from 8 to 28 cycles and
inserts a 100–1,000 cycle pause in the final 64 cases.

The [host driver](sim.py) loads compiled images and writes descriptors through
top-level pins. [The grader](grade.py) checks sampled edges and sigrok-cli
0.7.2 annotations from 3,840 captures. For Qi RX, sigrok sees the peer input
and the checker compares the chip's recovered bits and one-cycle strobes to
the stimulus. The other 320 cases check [SD lane readback](sd_lanes.py)
through the nibble link. The SD decoder covers CMD, not DAT. CEC checks the
last slot directly because the decoder may wait for another falling edge.
No trial establishes complete protocol conformance, analogue margins, or
forward progress for arbitrary traffic.

## Reproduce

Run from the repository root with Python, Verilator, Yosys, Icarus,
and sigrok-cli with libsigrokdecode 0.5.3 installed. Set SIGROK_CLI when using local binaries. Set LIBERTY to
the SG13 standard-cell typical library. The gate build generates functional
cell models from that same library. Both simulations use the SRAM model.

```sh
d=experiments/sigrok/blind
python3 -m architecture.compiler.lower build/blind/images "$d/programs.jsonl"
bash "$d/build.sh"
python3 "$d/run.py" --count 1
make temporal-area BUILD_DIR=build/blind LIBERTY="$LIBERTY"
bash "$d/gates.sh" build/blind/grid12/mapped.v
logs=$(mktemp -d)
python3 "$d/run.py" --gates > "$logs/0.log"
FOUR_STATE=1 python3 "$d/run.py" --gates --count 1 > "$logs/four-0.log"
python3 "$d/audit.py" "$logs" | diff -u "$d/results.csv" -
```

For parallel jobs, use `--shards N --shard I` with I from 0 through N−1 and
one log per shard. The audit requires every index exactly once. Use
`--only qi_rx` for a focused run. The updated baseline ran in Slurm job 3233621 on
debug. Its mapped Verilog SHA-256 was
`c0f75233915964d61137d6a6c40e514e0648f6ff4859932b6bc2e01d80e272bf`.

## 50 MHz peer and fault trials

[214 cases](stress_results.csv) ran on the debug partition in job 3233816.
Each case compares resolved pin traces between RTL and mapped logic. Six
also ran on a four-state mapped simulator. The simulations use ideal digital
pads without interconnect delay. These are additional tests of the selected
components, not 214 new protocols.

- SD CMD17 sends five bytes, generates CRC7 and checks a peer response on chip.
  The compiler allocates the fourth L site to qualify CMD for two equal samples.
  The scoreboard checks every transition, including the last CRC bit and release.
  Trials flip each response bit 1–46 independently and include truncated replies.
  Truncation only checks for premature completion during the observation window.
  The single-line model uses open drain and excludes native push-pull electrical timing.
- CEC checks ACK, NACK, dominant-bit contention and release after arbitration loss.
  IEC checks acknowledgement timing. Maple Bus distinguishes three and four
  response pulses. The peer supplies the response, and the host packs the TX lanes.
- Mixed traffic sends 800 bytes of Miller data while a Qi receiver reacquires
  jittered symbols. Qi TX fault trials rely on sigrok for parity and checksum
  verdicts. AM230x rejects short requests before accepting a valid one.

After building the simulators above, run the following from the repository root.

```sh
d=experiments/sigrok/blind
python3 -m architecture.compiler.lower build/blind/images "$d/stress.jsonl"
logs=$(mktemp -d)
mkdir -p "$logs/stress" "$logs/smoke"
python3 "$d/stress_run.py" >"$logs/stress/0.log"
for i in 12 13 14 15 134 136; do
  FOUR_STATE=1 python3 "$d/stress_run.py" --shards 214 --shard "$i" >"$logs/smoke/$i.log"
done
python3 "$d/audit.py" --stress "$logs" | diff -u "$d/stress_results.csv" -
PYTHONPATH=. .tools/peak39/bin/python "$d/prove.py"
```

The last command checks selected clock and CEC release properties. It does
not prove arbitrary protocol programs deadlock-free.

## Raw-byte compiler trials

[Native inputs](framed.jsonl) use two operations in the [GRID12 compiler](../../../architecture/compiler/operations.py).
The host loads one image per trial. Each program handles one packet per run.
The tests drive the host and GPIO pins and never inspect internal state.

| Operation | Allocation | Chip work | Boundary |
|---|---|---|---|
| `biphase_tx` | 4 L, 3 T, 1 S, 1 F | Preamble, start, LSB-first payload, parity, stop, checksum trailer and differential biphase encoding | Host supplies unframed bytes in one reader descriptor. For Qi Signal Strength this is the header 0x01 followed by one value. |
| `pulse_pair_rx` | 2 L, 1 T, 1 F | Counts falling edges, checks even then odd parity, rejects simultaneous falls and latches completion and validity | Tests Wiegand-26 parity. No credential readback, timeout or pulse-width validation. |

The four timer operations use a half-symbol clock, a preamble delay, a
four-phase byte sequencer and a trailer deadline. The shifter pauses during
framing. Eight LUT registers fold the outgoing payload one bit at a time.
The same register bank emits the trailer after the final payload bit. The
sample tile has room for one carry or CRC feedback bit. No trial uses the
shared CRC engine. All four logic tiles are occupied on TX.

The transmitter accepts `xor8`, `sum8` modulo 256 or reflected `crc8` with
zero seed and no final XOR. CRC polynomials use reflected notation with bit
7 set. The example uses 0x8C, CRC-8/MAXIM-DOW. The sum and CRC8 trials use
synthetic biphase packets to isolate arithmetic. The integrated trials below
exercise AM230x and Maple Bus on their own wires.

The local run matched 375 transmit and 120 receive traces across RTL and
SG13 typical mapped simulation. Five also matched in four-state replay
(Qi, addition, CRC8, a valid pulse pair frame and a simultaneous fall).
These are functional checks with no routing delay.

### Reproduce

From the repository root, use the simulation tools listed above. For
`--gates`, build the mapped simulator with the earlier synthesis commands.
Set `FOUR_STATE=1` for an additional Icarus replay.

```sh
d=experiments/sigrok/blind
python3 -m architecture.compiler.lower build/blind/images "$d/framed.jsonl"
bash "$d/build.sh"
python3 "$d/framed_run.py" --sigrok --gates --jobs 4
python3 "$d/parity_run.py" --gates --jobs 4
.tools/peak39/bin/python -m architecture.verification.check_framing
```

The transmit scoreboard compares the interval between every pair of edges,
drive enables, polarity and idle tail. The Qi sweep covers all 256 signal
values at 1 MHz and four at 50 MHz, with sigrok independently decoding those
260 packets. Other trials cover varied payload lengths, overflow, CRC and
DMA boundaries up to 1024 bytes. The receiver sweep uses four seeds per
fault position, including every single-bit flip, truncation, simultaneous
falls and valid packets. Truncation checks for premature completion only.

[Symbolic checks](../../../architecture/verification/check_framing.py) specialize
the production PEak LUT model with the emitted instructions. They cover
one-step recurrence, all 128 supported CRC8 polynomials, parity, collision
and output decisions. End-to-end timing is checked by simulation.

### Raw payload to GPIO

The original survey table describes the baseline. [These programs](integrity.jsonl)
replace its host-side checksums and line construction. Each handles one reply
or packet per run. The host still supplies the Maple header and payload.
Bus arbitration and turnaround are outside this transmit test.

| Operation | GRID12 allocation | Work on chip |
|---|---|---|
| AM230x at 1 MHz | 5 timer roles, 1 serial, 4 logic | Qualify the low request, reply, add four bytes modulo 256, reverse bit order and time all 40 bits |
| Maple at 50 MHz | 5 timer roles, 2 serial, 4 logic | Alternate clock and data, generate delimiters, fold XOR and send the trailer |

Two flexible tiles serve as timers. Maple uses a serial tile as a one-cycle
relay to fit a congested link. Both fit without using the shared checksum unit.
The [pin scoreboard](integrity_run.py) passed 320 cases per protocol with
sigrok decoding and SG13 typical mapped replay. These included 160 short
requests followed by valid requests and Maple packets of 0, 1, 2, 3, 7 and
15 data words. Two cases per protocol also passed four-state replay.

```sh
d=experiments/sigrok/blind
python3 -m architecture.compiler.lower build/blind/images "$d/integrity.jsonl"
bash "$d/build.sh"
python3 "$d/integrity_run.py" --sigrok --jobs 4
```

### Four-bit SD receive experiment

Each DAT edge advances four distinct CRC16 histories. The existing serial
engine processes one bit per cycle with one active remainder. Even ideal
time sharing at 50 MHz would cap it at 12.5 million DAT edges/s before
context switching. The four logic tiles hold 32 registered bits together.
These constraints motivate a parallel mode for sustained reception. They
do not rule out slower buffered algorithms.

The [PEak experiment](../../../architecture/crc/lanes.py) reuses the 71
checksum registers and adds eight. It holds 64 remainder bits, a high nibble,
an output byte and three flags. The source cannot pause for the sink.
A pending byte survives stalls. Completing another byte while blocked
sets sticky loss, which invalidates the block even with zero CRC residue.
The controller must clear state between modes, feed 1024 payload nibbles
and 16 trailer nibbles, enable packing only for payload, and check all
remainders after the last trailer edge. Normal FCS and parallel reception
are mutually exclusive.

| SG13 typical synthesis | Area µm² | Added µm² |
|---|---:|---:|
| Current FCS | 8,767.48 | 0 |
| Separate fixed bank with packing, excluding FCS | 6,158.07 | 6,158.07 |
| FCS with shared fixed 0x1021 mode | 11,211.82 | 2,444.34 |
| FCS with shared programmable mode | 13,004.71 | 4,237.23 |

Prefer the shared fixed mode for this workload. The measurements exclude
pad routing, framing control, SRAM integration and physical implementation.
The production chip still has the original FCS. The existing four-pin
readback test and the registered CRC experiment run separately.

```sh
.tools/peak39/bin/python -m architecture.verification.check_lanes
# Add --liberty PATH for synthesis. Yosys, Icarus and vvp must be available.
```

The check proves the PEak recurrences, mode selection, packing and emitted
kernels. Independent CRC-HQX vectors cover eight 512-byte blocks and each
of 64 single-bit trailer faults per block. Icarus replays the shared register
wrapper with clean data, a payload fault, a trailer fault and overflow.

# Temporal integrity controllers

[PEak model](temporal.py) · [Verification and synthesis](../verification/check_temporal_crc.py)

One controller has a two-bit PC and four 11-bit instructions. One wide
controller owns four 16-bit histories. Two island controllers each own two.
Scalar instructions use the bottom 32 bits of each controller's state.
Split mode advances selected lanes together with separate enable bits.
Only the two-controller design can run different operations concurrently.

| Bits | Meaning |
|---|---|
| 2–0 | CRC7, CRC16, CRC32, split CRC16, XOR8, SUM8, parity or custom CRC32 |
| 3 | Select one of two statically routed input bundles |
| 5–4, 7–6 | Success and failure PCs |
| 8 | Retain state into a compatible next phase |
| 9 | Check for zero residue on completion |
| 10 | Pair the island controllers for a joint decision |

CRC7 uses 0x09 and CRC32 uses 0x04C11DB7. Custom CRC32 takes all 32 profile
bits. Both CRC16 operations use the low 16 bits, fixed at 0x1021 in the
smallest variants. The fixed variants have no useful independent custom32
profile. CRC inputs are MSB first, one bit per enabled lane per cycle.
SUM8, XOR8 and parity take one byte. Reset and ordinary transitions seed zero.

A source supplies data, accepted-sample strobes and an end event. The last
sample contributes to the result even if end arrives on the same edge.
The result then holds until acknowledged. With immediate acknowledgement,
the first sample of the next phase can arrive two edges after end. A
non-stallable source needs that gap or an upstream buffer. External logic
must supply boundaries, consume the result and serialize any requested trailer.

In paired mode both units must be pending in paired instructions and both
consumers must assert readiness together. Consume only on commit. Either
zero-residue failure selects both failure branches. Independent instructions
ignore the other unit. The compiler must align paired phases, including
error exits. Missing end events or permanently withheld readiness can
block progress. The proof covers coordinated retirement, not general liveness.

The SD test repeats CMD17, checks a 47-bit response and checks four lanes
over 512 bytes and 16 CRC edges. It injects a response fault and a separate
fault on every DAT lane. An XOR phase after failure exercises arithmetic
reuse. This is a synthetic recovery action, not part of the SD protocol.

## Two island-local controllers with selectable polynomials

Production GRID12 instantiates two table controllers in
[the SoC](../chip/integration.v.in). [PEak port logic](island.py) connects
each one to a DMA byte tap and its own switch. The existing west FCS block
still handles older images with framing, stuffing and trailer insertion.
The separate GRID12_LOCAL experiment uses its original switch interface.

```text
                          S0 ---- S1 ---- S2 ---- S3
                           |       |       |       |
SRAM0 <-> DMA0 <--------> S4 ---- S5 ---- S6 ---- S7 <--------> DMA1 <-> SRAM1
           |               |       |       |       |              |
           +-> check0 <-> S8 ---- S9 --- S10 --- S11 <-> check1 <-+
```

The fixed upper-left I/O cluster feeds S0, S1 and S4 directly. S4 can
inject a pin event onto E2 while forwarding DMA data and valid on E0 and E1.

Pairing exchanges pending/paired, ready and failure. A DMA transfer needs
no acknowledgement from a checker. An unselected direct port drives zero.
With direct mode disabled the original PE mailbox bindings remain available.

With `table=True`, opcode 7 becomes CRC8. Each PC indexes one additional
selector bit, so successive phases can change polynomials without a reload.
Each island has 44 instruction bits and four selector bits. The wrapper packs both 44-bit programs first, then both four-bit
selector fields, in island order from the least significant end.

| Operation | Default | `alternate=True` |
|---|---|---|
| CRC7 | 0x09 | 0x45 |
| CRC8 | 0x07 | 0x31 |
| CRC16 or split16 | 0x1021 | 0x8005 |
| CRC32 | 0x04C11DB7 | 0x1EDC6F41 |

Both split lanes use the same polynomial with independent enables.
Retention requires the same operation and polynomial on both successor paths.
All eight choices use the zero seed and MSB-first recurrence. Protocols with
different initial values, reflection, final XOR or nonzero expected residues
need additional handling. The test divides `123456789` by each generator,
compares the remainder and feeds it back to check for zero residue.

## Compiler interface

The native GRID12 backend in the compiler checkout supports CRC profiles
on DMA streams. The JSON example below documents historical actor inputs
for the verification corpus. The general Python mapper has been removed.

The optional `program.islands` object accepts `west` and `east` independently.
For example, this fragment routes a raw west reader to an east writer and
checks each accepted write with the east CRC unit.

```json
{
  "sources": {},
  "islands": {
    "west": {"tx_advance": "east.rx_room"},
    "east": {
      "rx_capture": "west.tx_valid",
      "rx_data": "west.tx_data",
      "crc": {
        "observe": "write",
        "phases": [{"op": "crc16", "success": 0}],
        "shift": 1
      }
    }
  }
}
```

Reserve `reader` and `writer2` in the host interface for this example.
Direct transfers must fit within their respective 1 KiB banks. Omitting a
direction leaves its mailbox available. The compiler rejects a direct port
that also has a mailbox binding or conflicts with east paged writes.

Control inputs accept constants 0 and 1, I/O selectors 20–31 or 52–55,
an actor tap such as `["timer", 0]`, or a named boundary signal.
Each side exports `tx_data`, `tx_valid`, `rx_room`, `crc_data`, `crc_pending`
and `crc_fault` when the corresponding interface is enabled. Prefix a
signal with `west.` or `east.` to route it to a PE or another port.
The compiler allocates the same tracks for these connections and PE events.

The [instruction layout](isa.py) defines the phase width and opcodes. Source 0 observes DMA
`read` or `write`. Source 1 uses the mesh. The seven checker control keys
are `data`, `data1`, `enable`, `enable1`, `end`, `ack` and `shift`. Omitted
inputs are zero. In particular, a zero acknowledgement holds the completed
result. Paired programs need compatible progress and acknowledgement on
both sides. The compiler checks that both units declare pairing, while
the protocol must ensure they rendezvous.

## Production image

The 896-byte image and pin assignments are unchanged. Offsets below are
relative to byte 512 for west and 704 for east. Multi-byte fields are
little endian. Zero initialization disables both direct ports and checking.

| Byte offsets | Function |
|---|---|
| 38–43 | Four 11-bit instructions and four polynomial selectors |
| 44–47 bits 0–27 | Seven nibbles in order from low to high select mesh data 0 and 1, enables 0 and 1, end, acknowledge and shift |
| 47 bits 4–7 | Enable checker, observe writes instead of reads, direct TX, direct RX |
| 54–55 | Low three nibbles select TX advance, RX capture and RX data |

Direct DMA uses the west or east bank exclusively. Requests beyond its
1 KiB range terminate with descriptor error. The east dual-page receiver
takes precedence over direct RX. Direct TX sends the raw FIFO byte MSB first.
Select the original west endpoint for legacy FCS framing.

At S4 and S7 the three inward tracks carry data, valid and RX room.
The sender advances on valid and advance. The receiver samples on room
and capture. DMA selector codes 0/1 are constants, 2–5 are local taps,
6–8 and 9–11 are eastbound and westbound arrivals, and 12–15 are the first
two northbound and southbound arrivals. Route backpressure explicitly.

At S8 and S11 the three inward tracks carry result data, pending and fault.
Pending holds the result until acknowledge. Shift advances the read index
through the 32-bit result MSB first with wraparound. Narrow results occupy
the low bits. Selector codes 0/1 are constants, 2–5 are local taps, 6–8 are
arrivals from the interior and 9 is the first arrival from above. Other
codes read zero. Mesh byte operations take those eight pool bits in order.
The program selects the mesh with source 1.

Source 0 consumes accepted read or linear write bytes. The read endpoint
uses the last-byte indication. The write endpoint uses completion. CRC
operations serialize one byte over eight clocks, while XOR, sum and parity
consume one byte per clock. Split CRC on DMA drives only lane 0. Use the
mesh for two simultaneous lanes. A byte arriving while the serializer is
busy or the result is pending sets the fault track and is dropped by the
observer. The fault persists until leaving DMA observation or stopping.
Discard the result on overrun. A zero-residue branch alone cannot detect it.

Run `make temporal-islands` for independent model checks and pin-only replays
of simultaneous bank transfers, both observation directions and mesh input.
The image builder in [check_islands.py](../verification/check_islands.py)
exercises the hardware before compiler support.

## Reproduce isolated comparisons

From the repository root with Yosys, Icarus and vvp in PATH, run

```sh
.tools/peak39/bin/python -m architecture.verification.check_temporal_crc
```

Append `--liberty "$LIBERTY"` for SG13 typical synthesis. The wrapper includes
the scan chain, program and profile registers, live state and controller.
ABC delay comes from a separate constrained mapping with a unit buffer driver
and 5 fF output loads. It excludes wire delay and sequential timing.

| Controllers | Polynomial selection | Configuration bits | Area µm² | ABC delay ns |
|---:|---|---:|---:|---:|
| 1 | Fixed | 44 | 10,284 | 1.53 |
| 1 | Writable | 76 | 14,646 | 1.55 |
| 2 | Fixed | 88 | 16,035 | 1.55 |
| 2 | Writable, shared | 120 | 20,902 | 1.82 |
| 2 | Writable, independent | 152 | 23,060 | 1.69 |
| 2 | Per-phase table | 96 | 17,673 | 1.74 |

These are isolated totals. The existing stream engine includes encoding,
packing and trailer logic outside this prototype. Subtracting its area
would give a misleading chip delta. These figures exclude placement and stream routing.

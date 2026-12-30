# Physical addresses

Rows read west to east. Physical site number is the configuration cell,
starting at zero in the northwest. Columns 0–1 and 2–3 are separate islands.

```
             West island    East island
                L0 --- T1 ---- L2 --- T3
                 |      |       |      |
SRAM0 <-> DMA0--S4 --- L5 ---- T6 --- S7--DMA1 <-> SRAM1
           |     |      |       |      |    |
          CRC0--S8 --- T9 ---- L10 -- S11--CRC1
```

GPIOs enter at switches 0, 1 and 4. Horizontal links span both islands
on all three rows. Each label denotes a PE and its own switch.
DMA and CRC mesh ports attach to the switch. The CRC units can also
observe their own DMA byte streams.

Each site owns 64 bytes. L uses the existing paired LUT30 layout. T and S each have a local PC and four persistent words. Bytes 0–9 contain
a little-endian 80-bit integer, with PC 0 in its least significant 20 bits.
Bytes 24–30 hold nine six-bit fields with four-bit pin selectors in order (six local event
names, clear, data, sample). Bytes 31–32 contain four output indices
into the 16-entry result vector in [the tile wrapper](../mesh/array.v.in). Bytes 48–53 contain P0 through P2. P3 initializes from P0 while held and accepts live parameter writes. Only the refill port can update instructions during RUN.

| Bits | Field |
|---|---|
| 19–17 | WAIT, DELAY, COUNT, STREAK, CLOCK, TIMEOUT, SHIFT or XFER |
| 16–14, 13–11, 10–8 | Launch, advance, predicate (0 never, 1 always, 2–7 local events) |
| 7–6, 5–4 | True and false target PC |
| 3–2, 1–0 | Operand index and pulse tag |

The 12 switch boxes drive 118 one-bit track muxes. Nine horizontal links
carry three lanes each way (54 muxes), and eight vertical links carry
four lanes each way (64 muxes). The switch at site p owns seven bytes at 768 + 7p. Each lane takes
one nibble in east, west, north, south order. Unused boundary lanes have no track buffers. Horizontal-first routing has no reverse turns or combinational
cycles. Switch source IDs 0 and 1 are constants, 2–5 local outputs, 6–19
arrivals, 20–58 external events. DMA and integrity return pools use
this convention. A route never adds a registered hop.

Only S0, S1 and S4 receive the 16 upper-left I/O events directly. Source
selectors 20–31 and 52–55 read zero at other sites. Recompile older images
that used these selectors remotely. The router reserves PE paths first,
then routes remote I/O over available tracks. Each injection site has three
4-bit event selectors in otherwise unused west fields 3–5 (S0 and S4) or
north fields 6–8 (S1). For channel i in 0–2, east lane i uses code 8 and
south lane i uses code 15 to inject the selected event. Both directions
can share a channel. S4 retains separate DMA arrivals. Forwarding DMA and
I/O on the same link consumes distinct lanes. The switch configuration
still occupies 84 bytes, with 463 stored bits. Pad drive selection is
unchanged.

## Peripheral fields

`GRID12=1` in test/Makefile selects the new fabric at elaboration. Its
`mesh_3x4_temporal` image is 896 bytes including switch and endpoint
configuration. The SRAM, host registers, nibble protocol and sticky flags
retain their register addresses. Bytes 852–855 select TX0, RX0, TX1 and RX1.
The four 80-bit edge I/O blocks start at byte 856. Columns 0–1 own port 0
and columns 2–3 own port 1. Physical SRAM address bit 10 selects the bank.

Externally delimited bursts support four queued packet descriptors. Serial
PEs can Manchester encode, apply NRZI and insert or consume stuffed bits.
A shared checksum unit accepts bytes from one stream or follows routed
bit events. It handles 16- and 32-bit reflected checksums. The primary
reader can reserve its SRAM range through acknowledgement and replay it
on a retry. Bytes 295–303 configure the checksum, byte 310 selects packet
policy, bytes 311–313 hold the header match and bytes 314–316 select taps.

## Programmable packet checks

[Packet policy](../io/packet_policy.py) takes an eight-byte rule from the boot image.
Regenerate older packet profiles before using this layout.

| Byte | Meaning |
|---|---|
| 102–103 | Prefix value and reply byte |
| 104 | Minimum duration in bits 5–0, idle line pair in bits 7–6 |
| 105 | Early limit in bits 5–0, forbidden pair in bits 7–6 |
| 106 | Four two-bit classes indexed by the second byte’s low two bits |
| 107 | Minimum and maximum indices in low and high nibbles |
| 108 | Fixed last index in bits 3–0. Bits 4–7 enable prefix, complement, duration and forbidden-pair checks |
| 109 | Prefix comparison mask |

Serial site byte 17 selects the two-bit prefix and inverted fill (bit 2).
Byte 18 holds alignment parity choices. Byte 299 of the image selects the
equal-run threshold in bits 2–0 and tail width in bits 7–3.
A zero threshold disables insertion. A threshold of one inserts a complement
after each source bit once the first zero arms packing. Larger thresholds
include inserted bits in the next run. A zero tail ends at the last payload
bit, including any required final insertion.

Serial site byte 16 bit 1 selects an alternate result 15 for output enable.
It follows busy except when the final bit is high. Leave this bit clear
for the original falling clock pulse. Use the alternate only with a line
that can rise on release.

Byte 53 (P2 high) controls the serializer across all instruction pages.
On a serial site with frame operations, put timer intervals above 255 in
P0, P1 or the live operand. The page encoder rejects conflicting P2 uses.

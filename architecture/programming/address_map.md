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
Bits 7–6 give the number of data bits omitted before framed TX parity and
fill. Zero selects the full byte. LSB-first RX right-aligns by the same
count unless dynamic alignment is enabled. Raw TX is unchanged.
Byte 18 holds alignment parity choices. Byte 299 of the image selects the
equal-run threshold in bits 2–0 and tail width in bits 7–3.
A zero threshold disables insertion. A threshold of one inserts a complement
after each source bit once the first zero arms packing. Larger thresholds
include inserted bits in the next run. A zero tail ends at the last payload
bit, including any required final insertion.

Serial site byte 16 controls the following local functions. Timers store only bit 0.

| Bits | Meaning |
| --- | --- |
| 0 | Enable two-half instruction refill |
| 1 | Select drive instead of event on result 15 |
| 2 | Reserve a TX FIFO word until the sample input acknowledges it |
| 7–3 | Remaining symbol count, 1–16. Keep zero for the original result 15 |

With count zero, result 15 is the falling clock pulse or busy with a high
final bit released. With count N, event mode is high throughout symbol N
counting from the end. Drive mode is high while more than N remain.
Both use the registered frame state and the existing busy qualification.

Use reservation with a stable ready/valid source and a single commit pulse
after admission, before the next launch. An acknowledged word pops once.
Clear cancels a pending reservation without popping. A simultaneous commit
wins over clear. Stopping or resetting drops the reservation. Sample also
controls XFER capture, so dedicate it to commit on a TX-only site.

Serial bytes 19 and 20 are local to S4, S7, S8 and S11. The default
value of zero retains the original admission rules and selects byte 53
as the mode byte. These controls stay fixed across instruction refills.

| Byte 20 bit | Effect when set |
| --- | --- |
| 0 | Take serial modes from byte 19. P2 remains a full 16-bit operand. |
| 1 | Require a free receive slot before starting SHIFT or XFER. |
| 2 | Hold the FIFO head through XFER and pop on the final symbol. |

With bit 1, an unread word may be consumed on the launch edge. A frame
in flight or awaiting a delayed sample still owns the slot. A blocked
launch must remain asserted or be retried. The PE cannot pause a remote
sender. With bit 2, clear cancels the transmission without consuming the
word, including on the last edge. The sample input stays available for
RX. Use either bit 2 or external commit (byte 16 bit 2) on a site.

Both policies prevent same-edge reload of the affected frame. Leave
them disabled for uninterrupted back-to-back streams. DMA can prefetch
into its FIFO independently of serial consumption.

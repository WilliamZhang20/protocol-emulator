# GRID12 local execution

Run `make temporal-rtl` to emit the PEak controller and register wrapper.
Run `make temporal-check` for regeneration, prototype comparisons, routing
and a configuration-bus traversal of the 12-site array. The 3×5 chip
remains the compatibility reference while host and memory integration proceeds.

## Physical addresses

Rows read west to east. Physical site number is the configuration cell,
starting at zero in the northwest. Columns 0–1 and 2–3 are separate islands.

```
L T | S L
S F | F T
T L | L S
```

Each site owns 64 bytes. L uses the existing paired LUT30 layout. T, S
and F each have a local PC and four persistent words. Bytes 0–9 contain
a little-endian 80-bit integer, with PC 0 in its least significant 20 bits.
Bytes 24–30 hold nine six-bit source selectors in order (six local event
names, clear, data, sample). Bytes 31–32 contain four output indices
from compiler.OUTPUTS. Bytes 48–53 contain P0 through P2. P3 is writable
during execution. Configuration writes are gated off while running.

| Bits | Field |
|---|---|
| 19–17 | WAIT, DELAY, COUNT, STREAK, CLOCK, TIMEOUT, SHIFT or XFER |
| 16–14, 13–11, 10–8 | Launch, advance, predicate (0 never, 1 always, 2–7 local events) |
| 7–6, 5–4 | True and false target PC |
| 3–2, 1–0 | Operand index and pulse tag |

The switch at site p owns seven bytes at 768 + 7p. Each lane takes
one nibble in east, west, north, south order. Absent lanes have no
storage. Horizontal-first routing has no reverse turns or combinational
cycles. Global selectors 0 and 1 are constants, 2–5 local outputs, 6–19
arrivals, 20–61 external events. L and temporal sink numbers share
this convention. A route never adds a registered hop.

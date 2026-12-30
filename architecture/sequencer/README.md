# Shared instruction sequencer

Start in [Sequencer](execute.py). Instantiate it once per site. On every
call the input ports supply the current four 20-bit rows, constants, events
and stream handshakes. The instance retains its [registers](registers.py).
See [check_cycles](../verification/check_cycles.py) for a running example.

## Site roles

The timer PE supports sample-corrected CLOCK. The serial PE supports
all eight opcodes and shares one 16-bit register between its timer
and serializer. Map simultaneous operations to separate sites. Each
serial site selects one line code per configuration.

Both types store four 20-bit instructions. [Refill](../programming/pages.md)
splits the store into two pairs and updates the inactive pair from the
host or SRAM.

## One edge

1. `_fetch` selects the row at the current PC, applies the [page fence](paging.py)
   and [decodes](decode.py) the [instruction](isa.py). A parked PE sees WAIT
   with its launch input tied low.
2. `__call__` sets defaults and handles reset, clear, live parameters and WAIT.
   All reads use the same snapshot of the previous state.
3. [Serializer.step](../serial_pe/execute.py) handles SHIFT and XFER on S sites. It samples the old shift word
   before a simultaneous reload. [Timer.step](../timer_pe/execute.py) handles DELAY, COUNT, STREAK, CLOCK
   and TIMEOUT on both roles. Only T accepts external phase correction.
   Timing and shifting share the 16-bit work register.
4. Conditional writes to the same field take priority in source order.
   One assignment commits the complete next state. The returned pins describe
   the cycle before that edge. Inspect `pe.registers` for the new state.

With delayed XFER sampling, the final input arrives one edge after the
completion tag. The PC already selects the destination row. Bind both
rows to the same DIN source to finish sampling the original wire. The
partial word stays in the receive register until that edge, so one-bit
frames can complete on consecutive clocks. An overrun preserves the
unread word and raises the sticky fault.

With `END_ON_SAMPLE`, the last symbol stays on the wire until the sample
strobe. SHIFT also captures that last bit when the step strobe is low.
RX alignment is captured on admission and follows the word through delayed
sampling and output stalls. Updating the live length affects later words.
Fixed widths must be 1–16 bits and variable widths 1–15 bits. Invalid widths
or simultaneous NRZI and Manchester selection raise a fault on attempted
admission and leave the TX word unconsumed.

On serial sites, setting bit 1 of configuration byte 16 changes tap 15
from `pulse[0] && !level` to an output enable. It follows busy and releases
a high final symbol. A low final symbol remains driven. Route this tap to
pad OE when the receiver may take over during the last bit.

## Physical boundary

The `transition` adapter supplies arbitrary register contents to the same PE
for Magma and SMT. [Control wiring](control.v.in) connects the clock, the
instruction and operand latches, and named observation wires for proofs.
The [array](../mesh/array.v.in) connects each site to its switch. [Feedback](../mesh/feedback.py)
tracks completion outside the PE.

[Refill transport](../programming/refill.py) · [Page format](../programming/pages.md) ·
[Logic PE](../logic_pe/tile.py) · [Architecture index](../README.md)

## Mesh outputs during refill

The mesh needs two opcode tests per serial row and one per timer row.
[TapClasses](paging.py) samples them with the upcoming owner and full bits.
The PC selects among those local bits. The instruction latches and the host
run signal can no longer drive those tests through a switch chain in one cycle.

The last byte is already visible through its open latch when the clock
publishes the page. That edge captures the new tests too. An unpublished
row gives the same tap values as WAIT. No execution or mesh cycle is added.
The first running edge requires the normal boot settle interval.

[The symbolic check](../verification/formal/prove_taps.py) compares both
outputs and the complete next state with direct decode while the inactive
page changes.

# Shared instruction sequencer

Start in [Sequencer](execute.py). Instantiate it once per site. On every
call the input ports supply the current four 20-bit rows, constants, events
and stream handshakes. The instance retains its [registers](registers.py).
See [check_cycles](../verification/check_cycles.py) for a running example.

## Site roles

The timer PE supports sample-corrected CLOCK. The serial PE supports
all eight opcodes and shares one 16-bit register between its timer
and serializer. Map simultaneous operations to separate sites. Each
serial site selects one line code per configuration. The shared word has
one priority decision per source. [Updates](registers.py) masks the data
sources in parallel, with the last enabled write winning on the edge.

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
completion tag. The tile remembers the finishing row’s two-bit DIN
selector and samples that wire while the new row uses its own selector. The
partial word stays in the receive register until that edge, so one-bit
frames can complete on consecutive clocks. An overrun preserves the
unread word and raises the sticky fault.

With `END_ON_SAMPLE`, the last symbol stays on the wire until the sample
strobe. SHIFT also captures that last bit when the step strobe is low.
RX alignment is captured on admission and follows the word through delayed
sampling. On the publication edge the [formatter](../serial_pe/framing.py)
selects a byte from the completing 16-bit word. That byte stays registered
through stalls. Updating the live length affects later words.

The PE exports a 16-bit completion word to the local formatter. The tile
retains only two registered trailer bits, with bit zero also feeding the
local tap. Only S4 and S8 send trailers to the west DMA interface. The
[formal model](../verification/formal/array_model.py) observes the full
registered history inside each PE and checks the physical connections.
The independent 16-bit working shift register remains.
Fixed widths must be 1–16 bits and variable widths 1–15 bits. Invalid widths
or simultaneous NRZI and Manchester selection raise a fault on attempted
admission and leave the TX word unconsumed.

[Local frame controls](../serial_pe/boundary.py) expose a symbol position or
drive window on tap 15 and optionally defer TX consumption until a peer
confirms the frame or the last symbol leaves the PE. The receive policy
can reserve a free slot before launch. See [bytes 16 and 19–20](../programming/address_map.md) for timing
and compatibility with the original falling pulse and final-high release.

## Physical boundary

The `transition` adapter supplies arbitrary register contents to the same PE
for Magma and SMT. [Control wiring](control.v.in) connects the clock, the
instruction and operand latches, and named observation wires for proofs.
The [array](../mesh/array.v.in) connects each site to its switch. [Feedback](../mesh/feedback.py)
tracks completion outside the PE.

[Refill transport](../programming/refill.py) · [Page format](../programming/pages.md) ·
[Logic PE](../logic_pe/tile.py) · [Architecture index](../README.md)

## Mesh outputs during refill

[TapClasses](paging.py) decodes the instruction at the next PC. Each
serial PE registers two bits on the same edge as the PC, one for counter
rows and one for frame rows. Timer PEs only need the counter bit. These
registers isolate the mesh from instruction latch changes during refill.

The last byte is visible through its open latch when the clock publishes
the page. The decoder uses the incoming page owner and full flag. An
unpublished destination produces the same predicates as WAIT. The first
running edge requires the normal boot settle interval.

[The wrapper proof](../verification/formal/prove_state.py) checks the
registered predicates against the committed PC and publication flags.
[The refill proof](../verification/formal/prove_taps.py) compares cached
outputs and next state with direct decode while the inactive page changes.

## Dedicated timers

Timers never admit a frame. Their receive register, valid bit and frame
fault stay zero after reset, so the implementation ties their updates low.
[The substitution proof](../verification/formal/prove_timer_substitution.py)
checks the receive-idle invariant and compares every timing instruction
with the serial implementation under equal inputs. CLOCK requires phase
correction to be disabled. A reset-to-divergence trace checks why.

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

## Physical boundary

The `transition` adapter supplies arbitrary register contents to the same PE
for Magma and SMT. [Control wiring](control.v.in) connects the clock, the
instruction and operand latches, and named observation wires for proofs.
The [array](../mesh/array.v.in) connects each site to its switch. [Feedback](../mesh/feedback.py)
tracks completion outside the PE.

[Refill transport](../programming/refill.py) · [Page format](../programming/pages.md) ·
[Logic PE](../logic_pe/tile.py) · [Architecture index](../README.md)

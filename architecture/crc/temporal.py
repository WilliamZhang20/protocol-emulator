"""Temporal integrity endpoint. One PC owns one or two lane pairs."""

from peak import Peak, family_closure

from architecture.primitives.mux import select
from architecture.primitives.registers import register
from architecture.crc.isa import DEPTH, OPS, TABLE_OPS, WIDTH, STORE


def integrity_engine(pairs, table=False):
    if pairs not in (1, 2):
        raise ValueError(pairs)

    @family_closure
    def kernel(family):
        Bit = family.Bit
        size = pairs * 32
        Byte, Half, Word = (family.BitVector[n] for n in (8, 16, 32))
        Peer = family.BitVector[3]
        Acc = family.BitVector[size]
        State = family.BitVector[size + 3]
        Program = family.BitVector[STORE]
        Profile = family.BitVector[DEPTH] if table else Word
        # Data byte (low bits carry simultaneous serial inputs), advance mask, end.
        Input = family.BitVector[9 + 2 * pairs]
        Status = family.BitVector[4]

        def update(old, bit, polynomial, kind, width):
            feedback = bit ^ old[width - 1]
            return (old << kind(1)) ^ feedback.ite(polynomial, kind(0))

        class Endpoint(Peak):
            def __init__(self, current=None):
                self.state = register(family, State, current)

            def __call__(
                self,
                reset: Bit,
                ack: Bit,
                peer: Peer,
                code: Program,
                polynomial: Profile,
                source0: Input,
                source1: Input,
            ) -> Status:
                current = self.state
                acc = Acc(current[:size])
                pc = current[size : size + 2]
                pending = current[size + 2]
                inst = [select(list(code)[i::WIDTH], pc) for i in range(WIDTH)]
                op = family.BitVector[3](inst[:3])
                bus = inst[3].ite(source1, source0)
                data = Byte(bus[:8])
                split = op == OPS.index("split16")
                if table:
                    alternate = select(list(polynomial), pc)
                    taps16 = alternate.ite(Half(0x8005), Half(0x1021))
                else:
                    taps16 = Half(polynomial[:16])
                lanes = []
                for i in range(2 * pairs):
                    old = Half(acc[16 * i : 16 * i + 16])
                    nxt = update(old, data[i], taps16, Half, 16)
                    lanes.extend(list(bus[8 + i].ite(nxt, old)))

                # The first lane serves both the split and scalar CRC16 modes.
                low = Word(acc[:32])
                byte = Byte(low[:8])
                parity = byte[0]
                for bit in data:
                    parity = parity ^ bit
                small = (op == OPS.index("sum8")).ite(byte + data, byte ^ data)
                small = (op == OPS.index("parity")).ite(Byte([parity] + [Bit(0)] * 7), small)
                seven = op == OPS.index("crc7")
                if table:
                    eight = op == TABLE_OPS.index("crc8")
                    poly7 = alternate.ite(Word(0x45), Word(0x09))
                    poly8 = alternate.ite(Word(0x31), Word(0x07))
                    poly32 = alternate.ite(Word(0x1EDC6F41), Word(0x04C11DB7))
                    poly = seven.ite(poly7, eight.ite(poly8, poly32))
                    top = seven.ite(low[6], eight.ite(low[7], low[31]))
                else:
                    poly = (op == OPS.index("custom32")).ite(polynomial, Word(0x04C11DB7))
                    poly = seven.ite(Word(9), poly)
                    top = seven.ite(low[6], low[31])
                crc = (low << Word(1)) ^ (data[0] ^ top).ite(poly, Word(0))
                crc = seven.ite(crc & Word(127), crc)
                if table:
                    crc = eight.ite(crc & Word(255), crc)
                crc = (op == OPS.index("crc16")).ite(Word(lanes[:16] + [Bit(0)] * 16), crc)
                math = op[2] & ~(op[1] & op[0])
                scalar = math.ite(Word(list(small) + [Bit(0)] * 24), crc)
                wide = Acc(list(scalar) + [Bit(0)] * (size - 32))
                step = split.ite(Acc(lanes), bus[8].ite(wide, acc))

                # End includes the last accepted sample. Hold the result until consumed.
                fail = pending & inst[9] & (acc != Acc(0))
                # Only registered local status feeds the peer. Both consumers
                # must acknowledge together during paired phases.
                paired = inst[10] & Bit(pairs == 1)
                release = ack & (~paired | (peer[0] & peer[1]))
                commit = pending & release
                reject = fail | (paired & peer[2])
                target = [reject.ite(inst[6 + i], inst[4 + i]) for i in range(2)]
                next_pc = [commit.ite(t, p) for t, p in zip(target, pc)]
                held = (commit & ~inst[8]).ite(Acc(0), acc)
                value = pending.ite(held, step)
                valid = pending.ite(~release, bus[8 + 2 * pairs])
                state = State(list(value) + next_pc + [valid])
                self.state = reset.ite(State(0), state)
                return Status([~reset & pending & paired, ~reset & fail,
                               ~reset & ~pending & inst[3], ~reset & commit])

        return Endpoint

    return kernel


def endpoint(pairs, table=False):
    """Expose the accumulator and PC to synthesis and the single-edge proof."""
    engine = integrity_engine(pairs, table)

    @family_closure
    def kernel(family):
        Bit = family.Bit
        size = pairs * 32
        Peer = family.BitVector[3]
        State = family.BitVector[size + 3]
        Program = family.BitVector[STORE]
        Profile = family.BitVector[DEPTH] if table else family.BitVector[32]
        # Data byte (low bits carry simultaneous serial inputs), advance mask, end.
        Input = family.BitVector[9 + 2 * pairs]
        Result = family.BitVector[size + 7]

        Engine = engine(family)

        class EndpointStep(Peak):
            def __call__(
                self,
                reset: Bit,
                ack: Bit,
                peer: Peer,
                code: Program,
                polynomial: Profile,
                source0: Input,
                source1: Input,
                current: State,
            ) -> Result:
                unit = Engine(current)
                flags = unit(reset, ack, peer, code, polynomial, source0, source1)
                return unit.state.concat(flags)

        return EndpointStep

    return kernel

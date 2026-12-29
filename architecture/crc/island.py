"""Production edge ports for the two independently programmed integrity units."""

from peak import Peak, family_closure

from architecture.crc.temporal import STORE, WIDTH, endpoint
from architecture.primitives.mux import select

integrity_step = endpoint(1, table=True)


@family_closure
def boundary(family):
    """The switch can own either direction without stealing the other mailbox."""
    Bit = family.Bit
    Byte, Result = family.BitVector[8], family.BitVector[12]

    class Boundary(Peak):
        def __call__(
            self,
            direct_tx: Bit,
            direct_rx: Bit,
            pages: Bit,
            legacy_take: Bit,
            legacy_offer: Bit,
            legacy_byte: Byte,
            pop: Bit,
            full: Bit,
            payload: Byte,
        ) -> Result:
            rx = direct_rx & ~pages
            return Result(
                [direct_tx, rx, direct_tx.ite(pop, legacy_take), rx.ite(full, legacy_offer)]
                + list(rx.ite(payload, legacy_byte))
            )

    return Boundary


@family_closure
def observe(family):
    """Passive byte tap. One byte per eight clocks for CRC, one per clock for byte ops."""
    Bit = family.Bit
    Byte, Bundle, Code, State, Result = (family.BitVector[n] for n in (8, 11, STORE, 13, 24))
    Count = family.BitVector[3]

    class Observe(Peak):
        def __call__(
            self,
            run: Bit,
            receive: Bit,
            tx: Bit,
            tx_data: Byte,
            last: Bit,
            rx: Bit,
            rx_data: Byte,
            done: Bit,
            code: Code,
            pc: family.BitVector[2],
            pending: Bit,
            current: State,
        ) -> Result:
            inst = [select(list(code)[i::WIDTH], pc) for i in range(4)]
            active = run & ~inst[3]
            serial = ~inst[2] | (inst[1] & inst[0])
            take = receive.ite(rx, tx)
            data = receive.ite(rx_data, tx_data)
            finish = receive.ite(done, tx & last)
            count = Count(current[:3])
            busy = count != 0
            tail = Byte(current[3:11])
            lost = current[12] | (take & (busy | pending))
            start = take & ~pending & ~busy
            value = busy.ite(tail, data)
            bit = serial.ite(Byte([value[7]] + [Bit(0)] * 7), value)
            after = busy.ite(count - Count(1), (start & serial).ite(Count(7), Count(0)))
            end = (finish | current[11]) & ~pending
            bundle = Bundle(list(bit) + [busy | start, Bit(0), end & (after == 0)])
            state = State(list(after) + [Bit(0)] + list(value[:7]) + [end & (after != 0), lost])
            return Result(list(active.ite(state, State(0))) + list(active.ite(bundle, Bundle(0))))

    return Observe


@family_closure
def integrity_port(family):
    """Dedicated switch inputs, result shift index and registered-state status."""
    Bit = family.Bit
    Pool, Config, Index, State, Result = (family.BitVector[n] for n in (8, 28, 5, 35, 20))
    Code = family.BitVector[STORE]

    class IntegrityPort(Peak):
        def __call__(
            self,
            run: Bit,
            pool: Pool,
            routes: Config,
            code: Code,
            current: State,
            index: Index,
            lost: Bit,
        ) -> Result:
            inputs = [Bit(0), Bit(1)] + list(pool) + [Bit(0)] * 6
            lines = [select(inputs, routes[i : i + 4]) for i in range(0, 28, 4)]
            pc = current[32:34]
            pending = current[34]
            op = [select(list(code)[i::WIDTH], pc) for i in range(3)]
            byte_op = op[2] & ~(op[1] & op[0])
            data = byte_op.ite(pool, Pool(lines[:2] + [Bit(0)] * 6))
            shift = lines[6].ite(index + Index(1), index)
            next_index = (run & pending).ite(shift, Index(0))
            serial = select(list(current[:32])[::-1], index)
            check = select(list(code)[9::WIDTH], pc)
            bad = lost | (pending & check & (current[:32] != 0))
            return Result(
                list(next_index)
                + list(data)
                + lines[2:5]
                + [run & lines[5], run & pending & serial, run & pending, run & bad]
            )

    return IntegrityPort


@family_closure
def local_length(family):
    """Reject cross-bank direct requests through the descriptor's zero-length error."""
    Bit = family.Bit
    Addr, Wide = family.BitVector[11], family.BitVector[12]

    class LocalLength(Peak):
        def __call__(self, direct: Bit, east: Bit, base: Addr, length: Addr) -> Addr:
            limit = Wide(list(base[:10]) + [Bit(0)] * 2) + Wide(list(length) + [Bit(0)])
            wrong = (base[10] ^ east) | limit.bvugt(Wide(1024))
            return (direct & wrong).ite(Addr(0), length)

    return LocalLength


@family_closure
def take_byte(family):
    Bit = family.Bit

    class TakeByte(Peak):
        def __call__(self, direct: Bit, pop: Bit, packed_mode: Bit, consume: Bit, trailer: Bit) -> Bit:
            return direct.ite(pop, packed_mode.ite(consume, pop & ~trailer))

    return TakeByte

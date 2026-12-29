"""Programmable, passive checksum tap for one memory controller."""
from peak import Peak, family_closure
from architecture.primitives.mux import mux


@family_closure
def edge_crc(family):
    """Tap one local descriptor. One input byte per eight clocks, LSB first."""
    Bit = family.Bit
    Select = family.BitVector[2]
    Events = family.BitVector[3]
    Data = family.BitVector[24]
    Word = family.BitVector[32]
    Byte = family.BitVector[8]
    Count = family.BitVector[4]
    State = family.BitVector[45]

    class EdgeCRC(Peak):
        def __call__(self, clear: Bit, route: Select, moves: Events, data: Data,
                     polynomial: Word, seed: Word, current: State) -> State:
            crc = Word(current[:32])
            pending = Byte(current[32:40])
            left = Count(current[40:44])
            selected = [(route == i+1) & moves[i] for i in range(3)]
            load = selected[0] | selected[1] | selected[2]
            words = [Byte(data[8*i:8*i+8]) & Byte([selected[i]]*8) for i in range(3)]
            incoming = words[0] | words[1] | words[2]
            update = (crc << Word(1)) ^ (polynomial & Word([crc[31] ^ pending[0]]*32))
            active = left != 0
            collision = load & left.bvugt(Count(1))
            accept = load & ~collision
            value = Word(mux(active, update, crc))
            remain = Count(mux(accept, Count(8), Count(mux(active, left-Count(1), left))))
            queue = mux(accept, incoming, pending >> Byte(1))
            normal = State(list(value) + queue + list(remain) + [current[44] | collision])
            return State(mux(clear, State(list(seed)+[Bit(0)]*13), normal))
    return EdgeCRC

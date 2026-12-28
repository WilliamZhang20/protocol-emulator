"""Experimental four-lane integrity tap. No changes to the production image."""

from peak import Peak, family_closure


@family_closure
def lanes(family):
    Bit = family.Bit
    Word, Nibble, State = (family.BitVector[w] for w in (16, 4, 64))

    class Lanes(Peak):
        def __call__(
            self, clear: Bit, advance: Bit, data: Nibble, polynomial: Word, current: State
        ) -> State:
            result = []
            for i in range(4):
                old = Word(current[16 * i : 16 * i + 16])
                feedback = data[i] ^ old[15]
                update = (old << Word(1)) ^ (polynomial & Word([feedback] * 16))
                result.extend(list(clear.ite(Word(0), advance.ite(update, old))))
            return State(result)

    return Lanes


@family_closure
def ingress(family):
    """Pack two accepted nibbles into one byte, flag loss if the sink stalls."""
    Bit = family.Bit
    Nibble, Byte, State = (family.BitVector[w] for w in (4, 8, 15))

    class Ingress(Peak):
        def __call__(self, clear: Bit, take: Bit, data: Nibble, ready: Bit, current: State) -> State:
            high, held = Nibble(current[:4]), Byte(current[4:12])
            half, valid, lost = current[12], current[13], current[14]
            full = valid & ~ready
            write = take & half & ~full
            value = write.ite(Byte(list(data) + list(high)), held)
            pending = (take & ~half).ite(data, high)
            flags = [half ^ take, full | write, lost | (full & take & half)]
            return clear.ite(State(0), State(list(pending) + list(value) + flags))

    return Ingress


@family_closure
def overlay(family):
    """Select one mutually exclusive interpretation of the checksum registers."""
    Bit = family.Bit
    Legacy, Lanes, Queue, State = (family.BitVector[w] for w in (71, 64, 15, 79))

    class Overlay(Peak):
        def __call__(self, use_lanes: Bit, normal: Legacy, crc: Lanes, queue: Queue) -> State:
            parallel = State(list(crc) + list(queue))
            serial = State(list(normal) + [Bit(0)] * 8)
            return use_lanes.ite(parallel, serial)

    return Overlay

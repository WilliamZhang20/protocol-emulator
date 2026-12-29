"""PEak local descriptors, row taps and elastic credits."""
from peak import Peak, family_closure
from architecture.primitives.mux import mux
from experiments.row_memory.edge_crc import edge_crc


@family_closure
def descriptor(family):
    Bit = family.Bit
    Addr = family.BitVector[10]
    Count = family.BitVector[11]
    State = family.BitVector[22]

    class Descriptor(Peak):
        def __call__(self, rst_n: Bit, start: Bit, chain: Bit, previous: Bit,
                     enabled: Bit, retire: Bit, base: Addr,
                     length: Count, cursor: Addr, left: Count) -> State:
            launch = enabled & chain.ite(previous, start) & (left == 0)
            step = retire & ~(left == 0)
            ptr = mux(launch, base, mux(step, cursor + Addr(1), cursor))
            count = mux(launch, length, mux(step, left - Count(1), left))
            done = step & (left == 1)
            return State(ptr + count + [done]) & State([rst_n]*22)
    return Descriptor


@family_closure
def schedule(family):
    Phase = family.BitVector[2]
    Bit = family.Bit

    class Schedule(Peak):
        def __call__(self, rst_n: Bit, phase: Phase, limit: Phase) -> Phase:
            advance = rst_n & ~(phase == limit)
            return (phase + Phase(1)) & Phase([advance]*2)
    return Schedule


@family_closure
def tap(family):
    Bit = family.Bit
    Phase = family.BitVector[2]
    Site = family.BitVector[4]
    Mask = family.BitVector[12]

    class Tap(Peak):
        def __call__(self, phase: Phase, slot: Phase, site: Site, busy: Bit,
                     reader: Bit, valid: Bit, pending: Bit) -> Mask:
            eligible = reader.ite(valid, ~pending)
            active = busy & (phase == slot) & eligible
            return Mask([active & (site == i) for i in range(12)])
    return Tap


@family_closure
def request(family):
    """Only registered state can request a bank. Grant affects the next edge."""
    Bit = family.Bit
    Result = family.BitVector[1]

    class Request(Peak):
        def __call__(self, reader: Bit, busy: Bit, valid: Bit, pending: Bit) -> Result:
            return Result([reader.ite(busy & ~pending & ~valid, pending)])
    return Request


@family_closure
def credit(family):
    Bit = family.Bit
    Result = family.BitVector[2]

    class Credit(Peak):
        def __call__(self, rst_n: Bit, reader: Bit, valid: Bit,
                     pending: Bit, grant: Bit, response: Bit, move: Bit) -> Result:
            flight = reader.ite((pending | grant) & ~response, (pending | move) & ~grant)
            full = reader & (response | (valid & ~move))
            return Result([rst_n & flight, rst_n & full])
    return Credit


@family_closure
def buffer(family):
    Bit = family.Bit
    Result = family.BitVector[2]

    class Buffer(Peak):
        def __call__(self, rst_n: Bit, occupied: Bit, ready: Bit, present: Bit) -> Result:
            room = ~occupied | ready
            return Result([room, rst_n & (present | ~room)])
    return Buffer


@family_closure
def lane(family):
    Bit = family.Bit
    Byte = family.BitVector[8]
    Sources = family.BitVector[48]
    Enables = family.BitVector[6]
    Result = family.BitVector[16]

    class Lane(Peak):
        def __call__(self, dual: Bit, sources: Sources, enables: Enables) -> Result:
            data = [Byte(sources[8*i:8*i+8]) & Byte([enables[i]]*8) for i in range(6)]
            read = data[0] | data[1]
            write = data[2] | data[3] | data[4] | data[5]
            shared = read | write
            return Result(mux(dual,read,shared) + mux(dual,write,shared))
    return Lane


KERNELS = dict(row_descriptor=descriptor, row_schedule=schedule, row_tap=tap,
               row_request=request, row_credit=credit, row_buffer=buffer, row_lane=lane, row_crc=edge_crc)

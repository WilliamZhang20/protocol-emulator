"""Shared bit-serial CRC, equal-run packing and trailer sequencing."""
from peak import Peak, family_closure

from architecture.primitives.registers import Layout, register


STREAM = Layout("StreamState", crc=32, pending=8, count=4, skip=5, tail=3,
                overrun=1, encoded=8, filled=4, streak=3, previous=1,
                final_input=1, finished=1)


@family_closure
def stream_engine(family):
    Bit = family.Bit
    Three, Four, Five, Byte, Word, Config, State, Pins = [
        family.BitVector[n] for n in (3, 4, 5, 8, 32, 72, STREAM.width, 17)]

    class StreamEngine(Peak):
        def __init__(self, current=None):
            self.state = register(family, State, current)

        def __call__(self, enabled: Bit, rd_start: Bit, wr_start: Bit, cfg: Config,
                     control: Four, tx_valid: Bit, tx_take: Bit, tx_last: Bit,
                     rx_take: Bit, boundary: Bit, tx_byte: Byte, rx_byte: Byte) -> Pins:
            (crc, pending, count, skip, tail, overrun, encoded, filled, streak,
             previous, final_input, finished) = STREAM.unpack(self.state)
            pack = Byte(cfg[64:72]) == 32
            direct = cfg[70] & cfg[71]
            append, verify = cfg[71] & ~direct, cfg[70] & ~direct
            reset = (~enabled | (direct & control[0]) | (append & rd_start) |
                     (verify & (wr_start | boundary)))
            seed = pack.ite(Word(0), cfg[69].ite(Word(0xffff0000), Word(0xffffffff)))
            shifted = crc << Word(1)
            incoming = pack.ite(pending[7], direct.ite(control[3], pending[0]))
            update = shifted ^ ((incoming ^ crc[31]).ite(Word(cfg[:32]), Word(0)))

            # A stalled full output takes priority over loading another input.
            threshold = Three(cfg[32:35])
            insert = (threshold != 0) & (streak == threshold)
            trailer = skip != 0
            symbol = insert.ite(~previous, trailer.ite(crc[31], pending[7]))
            armed = (streak != 0) | ~symbol
            same = Three([~(previous ^ symbol)] * 3)
            run = ((streak & same) + Three(1)) & Three([armed] * 3)
            full = (filled == 8) | finished
            request = ~insert & (count == 0) & ~trailer & ~final_input
            emit = pack & ~full & ~request & ~reset
            drain = pack & full & tx_take & ~reset
            end = drain & finished
            accept = pack & ~full & request & tx_valid & ~reset
            advance = emit & ~insert
            payload = advance & ~trailer
            flush = advance & trailer
            last = (insert & final_input & ~trailer & (count == 0)) | (
                ~insert & trailer & (skip == 1) & (run != threshold))
            packed = Byte([(Three(filled[:3]) == 7-i).ite(symbol, encoded[i]) for i in range(8)])

            # In ordinary byte mode a load may coincide with the last bit.
            stream = ~pack & ~direct & ~reset
            send = stream & append & (tail != 0) & (count == 0) & tx_take
            load = stream & ~send & ((append & tx_take) | (verify & rx_take))
            read = load & ~trailer
            shift = stream & (count != 0)
            step = shift | (direct & control[1]) | (payload & armed)
            zero_bit = flush | (direct & ~control[1] & control[2])
            value = step.ite(update, zero_bit.ite(shifted, send.ite(crc << Word(8), crc)))
            value = reset.ite(seed, end.ite(Word(0), value))
            data = (accept | read).ite((accept | append).ite(tx_byte, rx_byte),
                   payload.ite(pending << Byte(1), shift.ite(pending >> Byte(1), pending)))
            left = (accept | read).ite(Four(8), (shift | payload).ite(count - Four(1), count))
            discard = (payload & final_input & (count == 1)).ite(Five(cfg[35:40]),
                      (flush | (load & trailer)).ite(skip - Five(1), skip))
            suffix = (load & append & tx_last).ite(cfg[69].ite(Three(2), Three(4)),
                     send.ite(tail - Three(1), tail))
            collision = overrun | (read & count.bvugt(Four(1)))
            width = (reset | drain).ite(Four(0), emit.ite(filled + Four(1), filled))
            repeat = (reset | end).ite(Three(0), emit.ite(run, streak))
            self.state = State(list(value) + list(data) + list(reset.ite(Four(0), left)) +
                          list(reset.ite(Five(cfg[64:69]), discard)) +
                          list(reset.ite(Three(0), suffix)) + [~reset & collision] +
                          list(emit.ite(packed, encoded)) + list(width) + list(repeat) +
                          [reset | emit.ite(symbol, previous),
                           ~reset & ~end & accept.ite(tx_last, final_input),
                           ~reset & ~drain & (finished | (emit & last))])

            # The byte handshake has a fixed five-bit stuffing boundary.
            consume = pack & ~full & (streak != 5) & (count == 0) & ~trailer & ~final_input
            valid = pack.ite(full, append & (tail != 0) & (count == 0))
            out = pack.ite(encoded, Byte([~crc[31-i] for i in range(8)]))
            checking = verify & ((count != 0) | rx_take)
            failed = verify & boundary & (overrun | (crc != cfg[32:64]))
            return Pins([~crc[31], consume] + list(filled) + [valid] + list(out) +
                        [checking, failed])
    return StreamEngine


@family_closure
def checksum(family):
    Bit = family.Bit
    Four, Byte, Config, State, Result = [family.BitVector[n] for n in (4, 8, 72, STREAM.width, STREAM.width + 17)]
    Engine = stream_engine(family)

    class ChecksumStep(Peak):
        def __call__(self, enabled: Bit, rd_start: Bit, wr_start: Bit, cfg: Config,
                     control: Four, tx_valid: Bit, tx_take: Bit, tx_last: Bit,
                     rx_take: Bit, boundary: Bit, tx_byte: Byte, rx_byte: Byte,
                     current: State) -> Result:
            unit = Engine(current)
            pins = unit(enabled, rd_start, wr_start, cfg, control, tx_valid, tx_take,
                        tx_last, rx_take, boundary, tx_byte, rx_byte)
            return unit.state.concat(pins)
    return ChecksumStep

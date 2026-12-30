"""Scoreboard packed DMA bytes against a bit-at-a-time polynomial division."""
from random import Random

from peak import family

from architecture.crc.stream import stream_engine
from architecture.verification.check_cycles import edge

POLY = 0x4599 << 17


def reference(data, threshold, width):
    bits = ''.join(f'{byte:08b}' for byte in data)
    crc = 0
    for bit in bits.lstrip('1'):
        feedback = int(bit) ^ (crc >> 31)
        crc = ((crc << 1) & 0xffffffff) ^ (POLY if feedback else 0)
    output = ''
    run = 0
    for bit in bits + f'{crc:032b}'[:width]:
        if run or bit == '0':
            run = run + 1 if output.endswith(bit) else 1
        output += bit
        if threshold and run >= threshold:
            output += '1' if bit == '0' else '0'
            run = 1
    return output


def check():
    rng = Random(7831)
    engine = stream_engine(family.PyFamily())()
    for threshold in range(8):
        for width in (0, 1, 15, 31):
            cfg = (32 << 64) | (width << 35) | (threshold << 32) | POLY
            edge(engine, cfg=cfg)
            for data in (b'\x10\xa5\x3c', b'\x20\xa5\x3c', b'\x55', b'\xff\x00', rng.randbytes(5)):
                expected = reference(data, threshold, width)
                index, output, held = 0, '', None
                valid = False
                for _ in range(6 * len(expected) + 32):
                    valid = valid or (index < len(data) and rng.randrange(3) != 0)
                    ready = rng.randrange(2)
                    pins = edge(engine, enabled=1, cfg=cfg, tx_valid=valid, tx_take=ready,
                                tx_byte=data[index] if valid else 0, tx_last=index == len(data)-1)
                    if valid and pins[1]:
                        index += 1
                        valid = False
                    if held is not None:
                        assert int(pins[2:15]) == held
                    held = None
                    if pins[6]:
                        if ready:
                            size = int(pins[2:6])
                            assert 1 <= size <= 8
                            output += f'{int(pins[7:15]):08b}'[:size]
                        else:
                            held = int(pins[2:15])
                    if pins[1] and index == len(data) and not valid and output == expected:
                        break
                else:
                    raise AssertionError((threshold, width, data, index, output, expected))
    print('PASS packed DMA stalls, all run thresholds, trailer boundaries and consecutive packets')


if __name__ == '__main__':
    check()

"""Post-route lane selection for the GRID15 dual-CRC corpus."""
import json
from pathlib import Path


def tune_east(stem):
    """Move an unbranched east route to the faster parallel tracks.

    Configured STA on run 52025106338 measured all nine lane combinations
    from switch 6 through 7 into shifter 9. Lane 1 on both hops raised
    SPI slack from -0.1558 to +2.4476 ns. Preserve every other consumer.
    """
    vector = Path(str(stem) + '.hex')
    data = bytearray().join(int(w, 16).to_bytes(4, 'little')
                            for w in vector.read_text().split())
    if len(data) != 1108:
        raise ValueError('expected a word-padded GRID15 dual image')

    def fields(base, count, width):
        bits = int.from_bytes(data[base:base+8], 'little')
        return [(bits >> (i*width)) & ((1 << width)-1) for i in range(count)]

    # Both east bundles have lane 0 in use and lane 1 free. The source
    # is local tap 0, the second hop forwards east, and sink 0 receives.
    if (data[1055], data[1062], data[600] & 31) != (1, 5, 6):
        return False
    # Switch 7 also has CRC injection. Reject any extra branch, including
    # turns, CRC observers, other PE sinks and shifter return signals.
    if data[192] & 15 or set(fields(580, 2, 4)) & {2, 3}:
        return False
    for base in (1062, 1069):
        slots = fields(base, 14, 4)
        if set(slots[1 if base == 1062 else 0:3] + slots[6:]) & {5, 6}:
            return False
    if set(fields(216, 3, 5) + fields(200, 5, 5) + fields(600, 6, 5)[1:]) & {6, 7}:
        return False

    load = Path(str(stem) + '.load.json')
    image = json.loads(load.read_text())
    if image['contract'] != 'mesh_3x5_edgeio_d_grid15_dual':
        raise ValueError('unexpected image contract')
    changes = {1055: 0x10, 1062: 0x60, 600: data[600] + 1}
    for offset, value in changes.items():
        write, = [w for w in image['load'] if w.get('addr') == 4096 + offset]
        if write['op'] != 'write' or write['value'] != data[offset]:
            raise ValueError(f'stale load byte {offset}')
        write['value'] = data[offset] = value
    vector.write_text(''.join(f"{int.from_bytes(data[i:i+4], 'little'):08x}\n"
                              for i in range(0, len(data), 4)))
    load.write_text(json.dumps(image, sort_keys=True, indent=1) + '\n')
    return True

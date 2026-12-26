"""Promote a bounded pair of raw GRID15 receive streams to independent SRAM pages."""
import json
from pathlib import Path

SHIFTERS = (6, 7, 9, 10, 13)
MASK_BYTE = 329


def bind_pages(stem):
    """Leave unbounded, packet, manually allocated and already mapped programs alone."""
    stem = str(stem)
    meta_path = Path(stem + '.mesh.json')
    meta = json.loads(meta_path.read_text())
    streams = meta['streams']
    if any(stream['port'] == 'page' for stream in streams.values()):
        return False
    names = [[n for n, s in streams.items() if s['port'] == kind]
             for kind in ('writer2', 'host')]
    if not all(len(group) == 1 for group in names):
        return False
    if meta.get('dma_buffers', {}).get('writer2') != {'base': 1536, 'bytes': 512}:
        return False
    names = [group[0] for group in names]
    plan = json.loads(Path(stem + '.plan.json').read_text())
    seen = set()
    for test in plan['tests']:
        sizes = dict.fromkeys(names, 0)
        for step in test['steps']:
            target = step.get('target')
            name = target.get('stream') if isinstance(target, dict) else None
            if name not in sizes:
                continue
            count = step.get('count')
            if step['op'] != 'read' or type(count) is not int or count < 0:
                return False
            sizes[name] += count
            if sizes[name] > 256:
                return False
            if count:
                seen.add(name)
    if seen != set(names):
        return False

    vector = Path(stem + '.hex')
    words = [int(x, 16) for x in vector.read_text().split()]
    if len(words) != 277 or words[82] & 0xff00:
        raise ValueError(f'{stem}: unexpected image size or occupied page mask')
    primary, secondary = ((words[243] >> shift) & 15 for shift in (13, 21))
    extra = streams[names[1]]['cell']
    endpoints = {primary, secondary, extra}
    if (not words[243] & (1 << 29) or len(endpoints) != 3
            or not endpoints.issubset(SHIFTERS)):
        raise ValueError(f'{stem}: inconsistent secondary DMA endpoints')
    mask = sum(1 << SHIFTERS.index(c) for c in (secondary, extra))
    load = Path(stem + '.load.json')
    obj = json.loads(load.read_text())
    ops = obj['load']
    address = 4096 + MASK_BYTE
    release = next(i for i, op in enumerate(ops) if i and op['addr'] == 8192)
    # The loader omits zero bytes. Check the actual DMA word before
    # assigning page ownership from the parallel hex image.
    dma = 4096 + 4 * 243
    writes = {op['addr']: op['value'] for op in ops[:release] if op['op'] == 'write'}
    if any(writes.get(dma + i, 0) != (words[243] >> (8 * i)) & 255 for i in range(4)):
        raise ValueError(f'{stem}: DMA load disagrees with image')
    if any(op['addr'] == address for op in ops[:release]):
        raise ValueError(f'{stem}: mask already present in load')
    i = next(i for i, op in enumerate(ops) if i and op['addr'] > address)
    ops.insert(i, dict(op='write', addr=address, value=mask))
    words[82] |= mask << 8
    for page, name in enumerate(names):
        streams[name].update(port='page', page=page)
    vector.write_text(''.join(f'{word:08x}\n' for word in words))
    for path, data in ((meta_path, meta), (load, obj)):
        path.write_text(json.dumps(data, sort_keys=True, indent=1) + '\n')
    return True

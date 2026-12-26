"""Offline image migration in a disposable chip checkout. Preserve all host operations."""
from pathlib import Path
import argparse
import json
import shutil
from study import ROOT, VARIANTS, read, pack


def convert(src, dest, mode, *, encode=pack):
    dest.mkdir()
    for path in src.glob('*.hex'):
        original = read(path)
        obj = json.loads(path.with_suffix('.load.json').read_text())
        ops = obj['load']
        release = next((i for i, op in enumerate(ops) if i and op['addr'] == 8192), None)
        if (not release or ops[0]['addr'] != 8192 or ops[0]['op'] != 'write'
                or ops[release]['op'] != 'write'
                or (ops[0]['value'], ops[release]['value']) not in ((14, 8), (6, 0))):
            raise ValueError(f'missing configuration reset or release in {path}')
        payload = bytearray(1106)
        for op in ops[1:release]:
            offset = op['addr'] - 4096
            if op['op'] != 'write' or not 0 <= offset < len(payload):
                raise ValueError(f'unexpected configuration operation in {path}')
            payload[offset] = op['value']
        if int.from_bytes(payload, 'little') != original:
            raise ValueError(f'load and hex disagree in {path}')
        encoded = encode(original, mode)
        if encoded is None:
            raise ValueError(f'{mode} cannot encode {path.name}')
        for item in src.glob(path.stem+'.*'):
            shutil.copy(item,dest)
        if original == encoded:
            continue
        words = len(path.read_text().split())
        (dest/path.name).write_text(''.join(f'{encoded >> (32*i) & 0xffffffff:08x}\n' for i in range(words)))
        load = dest/(path.stem+'.load.json')
        ops[1:release] = [dict(op='write',addr=4096+i,value=b)
                          for i,b in enumerate(encoded.to_bytes(1106,'little')) if b]
        load.write_text(json.dumps(obj,indent=2))


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode', choices=VARIANTS)
    p.add_argument('sources', type=Path, nargs='+')
    args=p.parse_args()
    dest=ROOT/'build/io-study'/args.mode
    for name in ['test/Makefile','test/tb.v','test/models','test/peers','test/cocotb_tests','tools/precommit_sim.py']:
        source=ROOT/name
        (dest/name).parent.mkdir(exist_ok=True)
        (shutil.copytree if source.is_dir() else shutil.copy)(source,dest/name)
    for source in args.sources:
        convert(source,dest/source.name,args.mode)

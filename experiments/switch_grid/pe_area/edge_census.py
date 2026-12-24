"""Screen native GRID15 placements for unsupported initial parameter writes."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from edge_study import ROOT, masks


def screen(rows):
    print(len(rows), 'mapped programs')
    for profile in ('mixed', 'late', 'wide', 'tails', 'byte'):
        allowed = masks(profile)
        misses = Counter()
        for items in rows.values():
            bad = {i['reg'] for i in items if i['kind'] == 'shifter' and i['cell'] != 7
                   and i['value'] & ~allowed.get(i['reg'], 0xffff)}
            if bad:
                misses[tuple(sorted(bad))] += 1
        print(profile, sum(misses.values()), 'unsupported placements by register', dict(misses))
    reserved = [name for name, items in rows.items() if any(
        i['kind'] == 'crc' and i['reg'] == 6 and i['value'] & 0x3000 for i in items)]
    print('CRC port field already used', reserved)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', type=Path, default=ROOT.parent/'protocol-emulator-compiler')
    parser.add_argument('--jobs', type=int, default=4)
    args = parser.parse_args()
    sys.path.insert(0, str(args.compiler.resolve()/'experiments/arch_study'))
    from grid15_census import workloads, build

    def compile_one(entry):
        name, data = entry
        with TemporaryDirectory() as tmp:
            source = Path(tmp)/Path(name).name
            source.write_bytes(data)
            result = build(args.compiler.resolve()/'target/debug/spatial', 'grid15', source)
            if result['status'] == 'ok':
                load = next((source.parent/'target').glob('*.load.json'))
                return name, json.loads(load.read_text())['pe_held']

    with ThreadPoolExecutor(args.jobs) as pool:
        screen(dict(filter(None, pool.map(compile_one, workloads()))))

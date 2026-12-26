"""Stretch simultaneous UART ingress while keeping all six original pin checks."""
from pathlib import Path
import argparse
import json
import random
import shutil
ROOT = Path(__file__).resolve().parents[3]


def generate(source, target, length, program='combo_sfull16_sfull16_sfull16'):
    if ROOT / 'build' not in target.resolve().parents:
        raise ValueError('use a fresh build/ destination')
    target.mkdir()
    for original in source.glob(program + '.*'):
        shutil.copy(original, target)
    path = next(target.glob('*.plan.json'))
    plan = json.loads(path.read_text())
    test = next(t for t in plan['tests'] if t['name'] == 'every port at once')
    plan['tests'] = [test]
    test['step_timeout_cycles'] = 500000
    for lane in range(3):
        payload = list(random.Random(71 + lane).randbytes(length))
        write = next(s for s in test['steps'] if s['op']=='write'
                     and s['target'].get('peer') == f'u{lane}_dev')
        read = next(s for s in test['steps'] if s['op']=='read'
                    and s['target'].get('stream') == f'u{lane}_recv')
        write['bytes'] = payload
        read.update(expect=payload, count=length)
    path.write_text(json.dumps(plan, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('target', type=Path)
    parser.add_argument('length', type=int)
    parser.add_argument('--program', default='combo_sfull16_sfull16_sfull16')
    args = parser.parse_args()
    generate(args.source, args.target, args.length, args.program)

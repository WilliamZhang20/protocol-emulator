"""Check switch images against both timer profiles, including split pads."""
from collections import Counter
from pathlib import Path
import sys
from contract import MIXED, timer_requirement

ROOT = Path(__file__).resolve().parents[2]


def audit(files, caps):
    used, violations = Counter(), []
    for path in files:
        words = [int(word, 16) for word in path.read_text().split()]
        if len(words) != 277:
            raise ValueError(f'{path}: expected a switch-grid image')
        bits = sum(word << (32*i) for i, word in enumerate(words))
        for cell, capability in caps.items():
            mode = bits >> (512*cell + 400) & 0xffff
            if not timer_requirement(mode):
                continue
            used[cell] += 1
            if capability < timer_requirement(mode):
                violations.append((path, cell))
    return used, violations


if __name__ == '__main__':
    corpus = ROOT/'experiments/grid_fabric/reorg/cascade'
    files = sorted(corpus.glob('compiled*sw/*.hex'))
    if not files:
        sys.exit('no cascade images')
    used, bad = audit(files, MIXED)
    print(f'{len(files)} images, resync counts {dict(sorted(used.items()))}')
    if bad:
        sys.exit(f'incompatible with mixed timer grid: {bad}')
    _, smaller = audit(files, {**MIXED, 14: 0})
    print('Images requiring remapping if cell 14 is basic:')
    for path, _ in smaller:
        print(path.relative_to(corpus))

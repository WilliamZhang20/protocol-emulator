"""Upper bound on LUT3 pairs sharing one LUT4 truth store, before pin routing."""
from collections import Counter
from functools import lru_cache
from itertools import permutations
import json
from pathlib import Path
import sys


def support(lut):
    pins = lut['select']
    variables = sorted(set(pins) - {18, 19})

    def evaluate(row):
        values = {pin: row >> i & 1 for i, pin in enumerate(variables)}
        values.update({18: 0, 19: 1})
        index = sum(values[pin] << i for i, pin in enumerate(pins))
        return lut['truth'] >> index & 1

    return {pin for i, pin in enumerate(variables)
            if any(evaluate(x) != evaluate(x ^ (1 << i))
                   for x in range(1 << len(variables)))}


# Split the truth table on its most significant address bit. Only A/B/C
# remain for shared data. Try either member as the source of both outputs.
BANKS = ({1, 10, 17, 18}, {2, 4, 9, 11}, {3, 5, 6, 7, 8, 11, 13, 14})


def fits(tile, i, j, signals, distance):
    regs = tile['registers']
    if tile['mirror'] or regs[i] ^ regs[j] != distance:
        return False
    inputs = (0, 1, 2, 3, 4, 5, 18, 19)
    mapping = [inputs[x] for x in tile['inputs'][:6]] + [6 + x for x in regs] + list(range(14, 18))

    def slot(x, k):
        if x < 6:
            return (x - k) % 6
        if 14 <= x < 18:
            return 14 + (x - 14 - k) % 4
        return x

    return any(all(slot(mapping[x], k) in bank for x, bank in zip(signals, banks))
               for k in (regs[i], regs[j]) for banks in permutations(BANKS, len(signals)))


def matching(tile, distance=0):
    luts = tile['spec']
    args = list(map(support, luts))

    @lru_cache(None)
    def pairs(left):
        if not left:
            return 0
        i, *rest = left
        best = pairs(tuple(rest))
        for j in rest:
            signals = args[i] | args[j]
            if distance and not fits(tile, i, j, signals, distance):
                continue
            if luts[i]['enable'] == luts[j]['enable'] and len(signals) <= 3:
                best = max(best, 1 + pairs(tuple(k for k in rest if k != j)))
        return best

    return pairs(tuple(range(len(luts))))


def study(directory):
    counts = {key: Counter() for key in ('combo', 'other')}
    for path in directory.glob('*.proof.json'):
        total = counts['combo' if '-combo_' in path.name else 'other']
        total['images'] += 1
        saved = 0
        for tile in json.loads(path.read_text()):
            if tile['wide']:
                total['wide'] += 1
                continue
            luts = tile['spec']
            total['occupied'] += len(luts)
            total['full'] += len(luts) == 8
            n = matching(tile)
            if n:
                for distance in (1, 2, 4):
                    total[f'xor{distance}'] += matching(tile, distance)
            total['full_pairable'] += len(luts) == 8 and n > 0
            saved += n
            total.update(len(support(lut)) for lut in luts)
        total['pairs'] += saved
        total['benefit'] += saved > 0
    print(counts)


if __name__ == '__main__':
    study(Path(sys.argv[1]))

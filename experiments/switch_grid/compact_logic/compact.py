"""Experimental compiler post-pass for the three switch-grid logic tiles."""
from itertools import permutations
from pathlib import Path

# Input i omits sources 3i..3i+2. Code 15 is tied low.
BANKS = tuple(tuple(s for s in range(18) if s//3 != i) + (18,) for i in range(4))


def selectors(old):
    # Bind distinct variables once. Constants and repeats are folded into truth.
    variables = tuple(dict.fromkeys(s for s in old if s < 18))
    for pins in permutations(range(4), len(variables)):
        if all(s in BANKS[i] for s,i in zip(variables,pins)):
            # Unused pins have no effect on the truth table. Code 0 keeps
            # selector bytes sparse for the host load sequence.
            codes = [0]*4
            for s,i in zip(variables,pins):
                codes[i] = BANKS[i].index(s)
            return codes, dict(zip(variables,pins))
    raise AssertionError(old)


def pack(f):
    if not (f & ((1 << 40)-1)):
        return 0
    old = [(f >> (16+5*i)) & 31 for i in range(4)]
    codes, pins = selectors(old)
    result = ((f >> 36) & 15) << 32
    result |= sum(code << (16+4*i) for i,code in enumerate(codes))
    for idx in range(16):
        address = sum(((idx >> pins[s]) & 1 if s < 18 else int(s == 19)) << j
                      for j,s in enumerate(old))
        result |= ((f >> address) & 1) << idx
    return result


FIELDS = [(368,144),(48,144),(312,56)]


def config(cell):
    return sum(((cell >> start) & ((1 << width)-1)) << (144*i)
               for i,(start,width) in enumerate(FIELDS))


def translate(image):
    for c in range(3):
        offset = 512*c
        cfg = config(image >> offset)
        if cfg >> 343:  # Actor layout unchanged.
            continue
        compact = sum(pack(cfg >> (40*k)) << (36*k) for k in range(8))
        for i,(start,width) in enumerate(FIELDS):
            mask = (1 << width)-1
            image &= ~(mask << (offset+start))
            image |= ((compact >> (144*i)) & mask) << (offset+start)
    return image


if __name__ == '__main__':
    import sys
    words = Path(sys.argv[1]).read_text().split()
    if len(words) != 277:
        raise ValueError("Expected a 277-word switch-grid image")
    new = translate(sum(int(w,16) << (32*i) for i,w in enumerate(words)))
    for i in range(len(words)):
        print(f'{(new >> (32*i)) & 0xffffffff:08x}')

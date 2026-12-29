# Logic PE

Start with the [paired logic tile](tile.py). Its `paired_tile` definition
implements one rising edge. It reads the current registers and inputs, selects
four visible outputs, and computes the next eight LUT registers and four host
flags. The [instruction layout](isa.py) names the available sources for
each pin. The [LUT function](datapath.py) is shared with the production
generator.

## Try a two-cycle program

Install the [pinned Python 3.9 environment](../requirements.txt).
From the repository root run

```sh
.tools/peak39/bin/python - <<'PY'
from architecture.verification.lut_vectors import assemble, encode, truth_table
from peak import family
from architecture.logic_pe.tile import paired_tile

# LUT0 samples input 1 XOR input 2 when input 0 is high.
xor = truth_table(lambda a, b, c, d: a ^ b)
lut = encode(xor, pins=('in1', 'in2', 'in3', 'in0'), enable='in0')
cfg = assemble([lut])
f = family.PyFamily()
tile = paired_tile(f)()
nibble = f.BitVector[4]
def edge(pins):
    return tile(f.BitVector[344](cfg), f.BitVector[8](pins), nibble(0), nibble(0),
                f.Bit(1), f.Bit(1), f.Bit(0))

assert int(edge(0b011)) == 0 and int(tile.q) == 1
assert int(edge(0)) == 1 and int(tile.q) == 1
PY
```

The first edge stores a one. The second cycle exposes it and holds the
register because input 0 is low. The LUT address is A + 2B + 4C + 8D.
LUT k rotates the six data inputs and four host flags by k. Register feedback,
inputs 6 and 7, and enable selectors do not rotate. Tile bit 248 selects
inputs 6 and 7 in place of 4 and 5 for enable codes 5 and 6. Output j uses
Q[j+4] if bit 240+j is set, otherwise Q[(j+1) mod 4] if bit 244+j is set,
otherwise Q[j].

## How one definition is used

| Interpretation | Entry point | What it checks or produces |
|---|---|---|
| Python | [paired_tile](tile.py) | Execute concrete instructions and inspect state |
| Symbolic | [tile and rtl](../verification/formal/prove_logic.py) | Prove every binary configuration, input and state against the production tile |
| Hardware | [paired_step](tile.py) | Expose current and next register values for [Magma](../peak_lower.py) |

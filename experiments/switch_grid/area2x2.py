import math, decode as D, route2x2 as R
A_IN, A_LAT = 12.5, 30.84          # um2 per mux input (IHP synth fit), per config latch
def mux(n): return n * A_IN + math.ceil(math.log2(n)) * A_LAT
sinks = {c: D.NSINK[D.KIND[c]] for c in range(15)}
today = sum(sinks[c] * mux(4 * len(D.ITEMS[c]) + 2) for c in range(15)) + 32 * mux(17)
print('today  sinks+window wires', round(today))
for T in (1, 2, 3):
    tr = 0
    for (s, d) in R.NODES:
        n = 4 * len(R.pes_at(s))
        up = (s[0] - R.DIRS[d][0], s[1] - R.DIRS[d][1])
        if 0 <= up[0] < R.SR and 0 <= up[1] < R.SC: n += T
        if d in 'NS':
            for e in 'EW':
                u = (s[0] - R.DIRS[e][0], s[1] - R.DIRS[e][1])
                if 0 <= u[0] < R.SR and 0 <= u[1] < R.SC: n += T
        tr += mux(n + 1)                       # +1: off
    sk = 0
    for c in range(15):
        n = sum(T for s in R.corners(c) for d in R.DIRS if R.land(s, d)) + 12 + 2
        sk += sinks[c] * mux(n)
    print(f'T={T}: tracks {len(R.NODES)*T} area {round(tr*T)}  sinks {round(sk)}  total {round(tr*T+sk)}  ({(tr*T+sk)/today-1:+.0%})  sink mux width ~{n}')

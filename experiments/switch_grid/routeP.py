"""Variant: T directional tracks + P 'PE-facing' outputs per switch (read only by
the switch's own PEs; inputs = its PEs' locals + every track arriving)."""
import collections, json, math, heapq
import decode as D, route2x2 as R
from pathlib import Path
def run(T, P, stems):
    base_nodes, base_succ = R.NODES[:], R.succ
    L = [((i, j), 'L') for i in range(R.SR) for j in range(R.SC)]
    def succ(n):
        if n[1] == 'L': return []
        s, d = n; t = R.land(s, d)
        return base_succ(n) + ([(t, 'L')] if P else [])
    R.NODES = base_nodes + (L if P else [])
    cap = lambda n: P if n[1] == 'L' else T
    # patch router capacity and successors
    orig = R.succ; R.succ = succ
    ok, failed, maxd = 0, [], collections.Counter()
    for st in stems:
        nets = R.nets_of(D.decode(D.load(st)))
        r = route(nets, cap)
        if r is None: failed.append(Path(st).name.split('.')[0]); continue
        ok += 1; maxd[max((R.depth(t, k[0]) for k, t in r.items()), default=0)] += 1
    R.succ = orig; R.NODES = base_nodes
    return ok, failed, maxd
def route(nets, cap, iters=60):
    hist = collections.Counter()
    for it in range(iters):
        use = collections.Counter(); trees = {}; pres = 0.5 * 1.6 ** it
        for (src, l), sinks in sorted(nets.items(), key=lambda kv: -len(kv[1])):
            tree, todo = set(), set(sinks); ssw = set(R.corners(src))
            cost = lambda n: (1 + hist[n]) * (1 + pres * max(0, use[n] + 1 - cap(n))) if cap(n) else 1e9
            while todo:
                pq, best, prev = [], {}, {}
                for n in R.NODES:
                    if n[0] in ssw and n not in tree and cap(n):
                        best[n] = cost(n); prev[n] = None; heapq.heappush(pq, (best[n], n))
                for n in tree: best[n] = 0; prev[n] = None; heapq.heappush(pq, (0, n))
                hit = None
                while pq:
                    c0, n = heapq.heappop(pq)
                    if c0 > best.get(n, 1e18): continue
                    done = [k for k in todo if n[0] in R.corners(k)]
                    if done: hit = (n, done); break
                    for m in R.succ(n):
                        if not cap(m): continue
                        c1 = c0 + (0 if m in tree else cost(m))
                        if c1 < best.get(m, 1e18): best[m] = c1; prev[m] = n; heapq.heappush(pq, (c1, m))
                if hit is None: return None
                n, done = hit
                while n is not None and n not in tree: tree.add(n); use[n] += 1; n = prev[n]
                todo -= set(done)
                for k in list(todo):
                    if any(t[0] in R.corners(k) for t in tree): todo.discard(k)
            trees[(src, l)] = tree
        over = [n for n in use if use[n] > cap(n)]
        if not over: return trees
        for n in over: hist[n] += use[n] - cap(n)
    return None
A_IN, A_LAT = 12.5, 30.84
def mux(n): return n * A_IN + math.ceil(math.log2(max(n, 2))) * A_LAT
def area(T, P):
    tot = 0
    for (s, d) in R.NODES:
        n = 4 * len(R.pes_at(s)) + 1
        up = (s[0] - R.DIRS[d][0], s[1] - R.DIRS[d][1])
        if 0 <= up[0] < R.SR and 0 <= up[1] < R.SC: n += T
        if d in 'NS':
            for e in 'EW':
                u = (s[0] - R.DIRS[e][0], s[1] - R.DIRS[e][1])
                if 0 <= u[0] < R.SR and 0 <= u[1] < R.SC: n += T
        tot += T * mux(n)
    for i in range(R.SR):
        for j in range(R.SC):
            s = (i, j); arr = sum(1 for d in R.DIRS if R.land(s, d))   # tracks arriving = tracks leaving
            tot += P * mux(4 * len(R.pes_at(s)) + arr * T + 1)
    for c in range(15):
        n = sum(T for s in R.corners(c) for d in R.DIRS if R.land(s, d)) + 4 * P + 14
        tot += D.NSINK[D.KIND[c]] * mux(n)
    return tot
if __name__ == '__main__':
    root = Path('/home/wzhang20/Documents/pe-edgeio-c/experiments/grid_fabric/reorg')
    stems = sorted(str(p)[:-4] for d in ('compiled', 'compiled_nibble') for p in (root / d).glob('*.mesh_3x5_edgeio_d.hex'))
    for T, P in ((1, 0), (1, 1), (1, 2), (2, 0)):
        ok, failed, maxd = run(T, P, stems)
        print(f'T={T} P={P}: routed {ok}/{len(stems)} failed {failed} max hops {sorted(maxd.items())} area {round(area(T,P))} ({area(T,P)/67121-1:+.0%} vs today 67.1k model)')

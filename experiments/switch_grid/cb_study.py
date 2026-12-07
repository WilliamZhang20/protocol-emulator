"""Connection-block variants on the 8-switch grid, uniform rows (T_h=3, T_v=2):
 A  sinks read every output slot of their switches (tracks + P PE outputs)
 B  sinks read only the P PE outputs (P = a per-switch connection block)
 C  classic FPGA: no P layer; sinks read the tracks leaving AND arriving at
    their switches (connection block straight off the channel)
Routability over the 82 compiled programs at today's placement, sink list
length (selector limit: 60 entries + 2 constants in 6 bits), area model."""
import collections, heapq, math, sys
from pathlib import Path
import decode as D, route2x2 as R, switch8 as S
root = Path(__file__).resolve().parents[1] / 'grid_fabric/reorg'
stems = sorted(str(p)[:-4] for d in ('compiled', 'compiled_nibble') for p in (root / d).glob('*.mesh_3x5_edgeio_d.hex'))
TH, TV = 3, 2
def cap_of(P): return lambda n: P if n[1] == 'L' else (TH if n[1] in 'EW' else TV)
def readable(mode):
    def ok(n, k):
        cs = R.corners(k)
        if mode == 'A': return n[0] in cs
        if mode == 'B': return n[1] == 'L' and n[0] in cs
        return n[1] != 'L' and (n[0] in cs or S.land(n[0], n[1]) in cs)
    return ok
def route(nets, cap, ok, nodes, succ, iters=120):
    hist = collections.Counter()
    for it in range(iters):
        use = collections.Counter(); trees = {}; pres = 0.5 * 1.6 ** it
        for (src, l), sinks in sorted(nets.items(), key=lambda kv: -len(kv[1])):
            tree, todo = set(), set(sinks); ssw = set(R.corners(src))
            cost = lambda n: (1 + hist[n]) * (1 + pres * max(0, use[n] + 1 - cap(n)))
            while todo:
                pq, best, prev = [], {}, {}
                for n in nodes:
                    if n[0] in ssw and n not in tree:
                        best[n] = cost(n); prev[n] = None; heapq.heappush(pq, (best[n], n))
                for n in tree: best[n] = 0; prev[n] = None; heapq.heappush(pq, (0, n))
                hit = None
                while pq:
                    c0, n = heapq.heappop(pq)
                    if c0 > best.get(n, 1e18): continue
                    done = [k for k in todo if ok(n, k)]
                    if done: hit = (n, done); break
                    for m in succ(n):
                        c1 = c0 + (0 if m in tree else cost(m))
                        if c1 < best.get(m, 1e18): best[m] = c1; prev[m] = n; heapq.heappush(pq, (c1, m))
                if hit is None: return None
                n, done = hit
                while n is not None and n not in tree: tree.add(n); use[n] += 1; n = prev[n]
                todo -= set(done)
                for k in list(todo):
                    if any(ok(t, k) for t in tree): todo.discard(k)
            trees[(src, l)] = tree
        over = [n for n in use if use[n] > cap(n)]
        if not over: return trees
        for n in over: hist[n] += use[n] - cap(n)
    return None
A_IN, A_LAT = 12.5, 30.84
mux = lambda n: n * A_IN + math.ceil(math.log2(max(n, 2))) * A_LAT
def evaluate(mode, P):
    cap = cap_of(P); ok = readable(mode)
    nodes = S.TRACKS + (S.LN if P else [])
    succ = (lambda n: [m for m in S.succ(n) if m[1] != 'L']) if not P else S.succ
    fails = [Path(s).parent.name + '/' + Path(s).name.split('.')[0] for s in stems
             if route(R.nets_of(D.decode(D.load(s))), cap, ok, nodes, succ) is None]
    pred = collections.defaultdict(int)
    for n in S.TRACKS:
        for m in succ(n): pred[m] += cap(n)
    area = sum(cap(n) * mux(4 * len(R.pes_at(n[0])) + pred[n] + 1) for n in nodes)
    widths = []
    for c in range(15):
        w = sum(cap(n) for n in nodes if ok(n, c)) + 12
        widths.append(w); area += D.NSINK[D.KIND[c]] * mux(w + 2)
    return fails, area, widths
if __name__ == "__main__":
  for mode, P in [('A', 6), ('B', 6), ('B', 8), ('C', 0)]:
    fails, area, w = evaluate(mode, P)
    print(f'{mode} P={P}: fails {fails or "none"}  area {area/1000:.0f}k ({area/67121-1:+.0%})  sink list {min(w)}-{max(w)} entries (limit 60)', flush=True)

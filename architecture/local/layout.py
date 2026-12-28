"""Static wiring choices. The physical pin cluster is always anchored at site 0."""

from dataclasses import dataclass

from architecture.interconnect.fabric import STEP, TILES

CHAIN = (0, 1, 2, 3, 7, 6, 5, 4, 8, 9, 10, 11)
# 60 wires per site before specialization. Only site zero sees the 16 I/O events.
TAPS, TRACKS, SERVICE, IO = 0, 4, 28, 44


@dataclass(frozen=True)
class Layout:
    h: int = 4
    v: int = 4
    fanin: int = 16
    shared: int = 0
    stagger: bool = True
    topology: str = "snake"
    paired: int = 0
    bypass: int = 0
    sparse: int = 0
    neighbor: int = 0

    def __post_init__(self):
        if any(
            flag not in (0, 1)
            for flag in (self.paired, self.bypass, self.sparse, self.neighbor, self.stagger)
        ):
            raise ValueError(self)
        if self.paired and self.sparse:
            raise ValueError("paired injection needs four selector bits")
        if not (
            2 <= self.h <= 6
            and 2 <= self.v <= 6
            and self.fanin in (8, 16, 32)
            and self.shared in (0, 4, 6)
            and self.topology in ("snake", "row", "column")
        ):
            raise ValueError(self)
        if self.shared * (self.fanin.bit_length() - 1) > 24:
            raise ValueError("shared selectors exceed the logic tile configuration field")

    @property
    def paths(self):
        if self.topology == "snake":
            return (CHAIN,)
        if self.topology == "row":
            return tuple(CHAIN[i : i + 4] for i in range(0, 12, 4))
        return tuple(tuple(range(i, 12, 4)) for i in range(4))

    @property
    def widths(self):
        return self.h, self.h, self.v, self.v

    def lanes(self, d):
        start = sum(self.widths[:d])
        return range(start, start + self.widths[d])

    def owner(self, p):
        # Each pair shares its outer switch, keeping both SRAM ports at the edges.
        return p - p % 4 + (3 if p % 4 >= 2 else 0) if self.paired else p

    def neighbor_site(self, p, d):
        stride = 3 if self.paired and d < 2 else 1
        q = p + STEP[d] * stride
        if self.owner(p) != p:
            return None
        if 0 <= q < 12 and (d >= 2 or p // 4 == q // 4):
            return q
        return None

    def straight(self, p, d, i):
        # Last lane traverses intermediate switches without a programmable mux.
        return self.bypass and i == self.widths[d] - 1 and self.neighbor_site(p, d ^ 1) is not None

    def switch(self, p, d, i):
        # Mandatory same-track continuation. Only horizontal -> vertical turns.
        straight = TRACKS + self.lanes(d)[i]
        turns = []
        if d >= 2:
            for side in (0, 1):
                turns.extend(
                    TRACKS + self.lanes(side)[(i + k) % self.h]
                    for k in range(min(2 if self.stagger else 3, self.h))
                )
        choices = list(range(4)) + [straight] + turns
        # Corner has no straight predecessor east or south. Use those slots for I/O.
        if p == 0:
            choices = list(range(4)) + ([TRACKS + j for j in self.lanes(1)] if d == 3 else [])
            if self.paired:
                choices += list(range(60, 64))
            # The eastbound straight input at site 0 comes from west SRAM.
            if d == 0:
                choices += [IO + (i * 5 + k) % 16 for k in range(14 - len(choices))]
                return choices + [straight]
            return choices + [IO + (i * 5 + k) % 16 for k in range(15 - len(choices))]
        if self.sparse:
            return choices[:5] + (
                [turns[0], turns[len(turns) // 2]]
                if turns
                else [SERVICE + (2 * i + d * 8 + k) % 16 for k in range(2)]
            )
        if self.paired:
            choices += list(range(60, 64))
        return choices + [SERVICE + (i * 5 + d * 3 + k) % 16 for k in range(15 - len(choices))]

    def sink(self, j):
        # Interleave track subsets across inputs. Every input retains both constants.
        tracks = [
            TRACKS + self.lanes(d)[(j + k) % self.widths[d]]
            for k in range(max(self.h, self.v))
            for d in range(4)
            if k < self.widths[d]
        ]
        nt = {8: 4, 16: 8, 32: min(16, len(tracks))}[self.fanin]
        choices = [None, -1] + list(range(1 if self.fanin == 8 else 4)) + tracks[:nt]
        if self.neighbor:
            # One direct tap per cardinal neighbor, rotated by sink.
            choices[-1] = IO + j % 4
        return choices + [SERVICE + (j + 9 * k) % 16 for k in range(self.fanin - len(choices))]

    def mask(self, p):
        return sum(
            (7 if self.sparse and p else 15) << (4 * i)
            for d in range(4)
            if self.neighbor_site(p, d) is not None
            for k, i in enumerate(self.lanes(d))
            if not self.straight(p, d, k)
        )

    def edges(self):
        for p in range(len(TILES)):
            for d in range(4):
                if self.neighbor_site(p, d) is not None:
                    for i in self.lanes(d):
                        yield p, self.neighbor_site(p, d), i

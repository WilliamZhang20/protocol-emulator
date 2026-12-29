# Tile-aware placement regions for the mesh chip (FABRIC_REORG.md step 7).
#
# OpenROAD places the flattened netlist with no notion of the mesh's cells.
# This step recovers each mesh cell's logic from the names that survive
# flattening and gives each cell a rectangular INCLUSIVE region laid out
# like the logical mesh (row 0 at the top, column 0 at the left), with a
# channel between regions for inter-cell routing and unassigned glue:
#
#   1. Seeds: an instance on a net named inside cell c's generate scope
#      (`...cells[c]...`) or on per-cell configuration bit i (`cfg[i]`,
#      i // CELL_BITS == c) belongs to cell c. The separate top-level
#      `store.byte_` latches hold word-network and shared-window settings:
#      word-network bytes are colocated with the CRC/word port, while shared
#      window settings remain global instead of being charged to cell 0.
#   2. Every other instance takes the label of the nearest seed through the
#      netlist (multi-source breadth-first search over nets with at most
#      MAX_FANOUT pins, so clock, reset and broadcast nets do not merge
#      cells); instances no seed reaches, or reached first from host /
#      stream logic, stay unconstrained.
#   3. Column widths follow the largest cell of each column and row heights
#      the largest of each row (logic area / TARGET utilization), scaled to
#      the core; each box is shrunk by MARGIN on every side (the channel).
#
# It prints the assignment, each region's box and its utilization (cell
# area over free area, SRAM and obstructions removed), so a run's log says
# whether a region was overfull before placement started.
import collections
import json
import math
import random
import re

import click
import odb
from reader import click_odb

CELL = re.compile(r"(?:^|[./])cell_block\[(\d+)\]\.")
CFG = re.compile(r"^(?:.*\.)?cfg\[(\d+)\]$")
# Production uses grid.site[p]. GRID12_LOCAL emits separate PEak logic,
# route configuration latches and track buffers for the same physical site.
SWITCH = re.compile(
    r"(?:^|[./])(?:grid\.site\[(\d+)\]\.|array\.(?:switch|route_cfg|track)_(\d+)[_.])"
)
OTHER = re.compile(r"^(host|fabric\.memory|fabric\.rd|fabric\.wr|store\.(?!byte_))\.?")


def physical(inst):
    """Tap, end-cap and filler cells: placed by the flow, not logic."""
    t = str(inst.getMaster().getType()).upper()
    n = inst.getMaster().getName().lower()
    return any(k in t for k in ("WELLTAP", "ENDCAP", "SPACER", "TIEHIGH_NEVER")) or \
        any(k in n for k in ("tap", "endcap", "fill", "decap"))


def fixed(inst):
    if inst.getMaster().isBlock() or physical(inst):
        return True
    try:
        return str(inst.getPlacementStatus()).upper() in ("FIRM", "LOCKED", "COVER")
    except Exception:
        return False


@click.command()
@click.option("--rows", default=3, type=int)
@click.option("--cols", default=5, type=int)
@click.option("--cell-bits", default=512, type=int)
@click.option("--margin", default=4.0, type=float, help="channel half-width, um")
@click.option("--target", default=0.85, type=float, help="outside logic utilization limit (placer accounting)")
@click.option("--cell-limit", default=0.85, type=float,
              help="a cell region's logic utilization limit (placer accounting; GPL-0301 at 1.0)")
@click.option("--charge-gpl-blockages", default=1, type=int,
              help="1: charge every region the whole GPL blockage area (the placer's accounting seen in run "
                   "45963905292); 0: charge only a region's own overlap")
@click.option("--reserve-top", default=0.0, type=float,
              help="um along the core's top edge left out of the grid, for the logic no cell owns "
                   "(host interface, configuration store, stream engines)")
@click.option("--assign", type=click.Choice(["first", "vote"]), default="first",
              help="first: an instance takes the first cell that reaches it (seed net order, then BFS). "
                   "vote: an instance on nets of several cells is shared (unconstrained); propagation "
                   "runs in waves and takes a cell only with --vote-share of the neighbours' votes")
@click.option("--vote-share", default=0.75, type=float)
@click.option("--clusters-out", default="",
              help="write one OpenROAD placement_cluster command per cell to this Tcl file and create "
                   "no regions (soft grouping for global placement instead of fences)")
@click.option("--cluster-size", default=0, type=int,
              help="with --clusters-out: split each cell into connected chunks of at most this many "
                   "instances (0: one cluster per cell)")
@click.option("--seed", default=0, type=int,
              help="1: create no regions; give every assigned instance a start position inside its "
                   "cell's slot of a uniform grid (jittered), and every other instance the mean of its "
                   "seeded neighbours, for global placement without initial placement")
@click.option("--seed-spread", default=0.8, type=float,
              help="fraction of its slot (centred) a seeded instance may start in")
@click.option("--seed-area-slots", default=0, type=int,
              help="1: seed slots sized by cell area (row heights by row area, widths by cell area)")
@click.option("--seed-switches", default=0, type=int,
              help="1 (with --seed): seed each GRID12 switch within its own PE slot.")
@click.option("--seed-switch-util", default=0.6, type=float,
              help="utilization that sizes a switch's seed box (box area = switch area / this)")
@click.option("--seed-switch-anchor", type=click.Choice(["none", "seq", "all"]), default="none",
              help="with --seed-switches: hold switch g's sequential cells (seq) or all its cells (all) FIRM "
                   "on a lattice over its switch box through global placement; Project.RestoreObstructions "
                   "frees them (property mesh_anchor) right after")
@click.option("--seed-zones", default="[]",
              help="with --seed: JSON list of {name, match, box: [x0, y0, x1, y1] um, anchor: none|seq|all}. "
                   "For anchor=seq, seq_stride holds every nth shuffled register. "
                   "For anchor=all, optional gate_stride keeps all registers and every nth shuffled gate. "
                   "Logic on nets whose name matches `match` (a regex, escapes removed) is its own group, "
                   "started in `box` (anchored like the switches); groups n + 100 + z")
@click.option("--seed-pe-inset", default="{}",
              help="with --seed: JSON {bottom: um, left0: um}: PE slots leave a band of this height at the "
                   "bottom of the core and this width at the left of row 0. Optional anchors per PE, bottom_x bounds in um. "
                   "GRID12 accepts a top inset in um and uniform rows accept columns [[left,right],...].")
@click.option("--max-fanout", default=24, type=int)
@click.option("--gpl-blockages", default="[]", help="Global-placement rectangles in um (JSON list).")
@click.option("--geometry-search", is_flag=True,
              help="Search nonuniform row/column dimensions for a feasible region layout.")
@click.option("--row-flex", default=0, type=int,
              help="Allow each physical row to use independent column widths.")
@click.option("--enabled", default=1, type=int, help="0: leave the design unconstrained")
@click.option("--guidance", default=1, type=int,
              help="0: remove/restore GPL obstructions without creating PE regions")
@click_odb
def regions(reader, rows, cols, cell_bits, margin, target, cell_limit, charge_gpl_blockages, reserve_top, assign, vote_share, clusters_out, cluster_size, seed, seed_spread, seed_area_slots, seed_switches, seed_switch_util, seed_switch_anchor, seed_zones, seed_pe_inset, max_fanout, gpl_blockages,
            geometry_search, row_flex, enabled, guidance):
    block = reader.block
    if not enabled:
        print("[INFO] mesh regions: disabled (MESH_REGIONS 0); placement unconstrained")
        return
    # OpenROAD's global placer charges every region the whole design's
    # placement-blockage area (run 45963905292: 15,850 um2 per region, the
    # FP_OBSTRUCTIONS beside the SRAMs). They come out for global placement
    # and Project.RestoreObstructions puts them back before detailed
    # placement, which legalizes the cells out of them.
    removed = 0
    for b in list(block.getBlockages()):
        odb.dbBlockage_destroy(b)
        removed += 1
    print(f"[INFO] mesh regions: {removed} placement blockages removed for global placement")
    if not guidance:
        print("[INFO] mesh regions: GPL-only locality guidance disabled; obstruction lifecycle retained")
        return
    dbu = block.getDefUnits()
    n = rows * cols
    label = {}
    direct = set()
    direct_kind = {}
    direct_net = {}
    insts = [i for i in block.getInsts() if not i.getMaster().isBlock()
             and not i.getMaster().getName().startswith(("sg13cmos5l_fill", "sg13cmos5l_decap"))
             and not fixed(i)]

    zones = json.loads(seed_zones) if seed else []
    zone_re = [re.compile(z["match"]) for z in zones]
    ZONE0 = n + 100
    # A stream tap touches shared nets. Propagating its label through the
    # neighboring FIFO, host and mailbox logic can overfill the narrow edge.
    direct_only = {ZONE0 + i for i, zone in enumerate(zones) if zone.get("direct_only")}

    def zone_of(name):
        for z, rx in enumerate(zone_re):
            if rx.search(name):
                return ZONE0 + z
        return None

    def net_owner(net):
        name = net.getName().replace("\\", "")     # OpenROAD escapes [ ] in names
        if seed_switches:
            m = SWITCH.search(name)
            if m:
                return n + int(m.group(1) or m.group(2))      # groups n .. n + switches - 1
        z = zone_of(name)
        if z is not None:
            return z
        m = CELL.search(name)
        if m:
            return int(m.group(1))
        m = CFG.match(name)
        if m and int(m.group(1)) < n * cell_bits:
            return int(m.group(1)) // cell_bits
        if OTHER.match(name):
            return "other"
        return None

    frontier = collections.deque()
    for net in block.getNets():
        if net.getSigType() in ("POWER", "GROUND", "CLOCK"):
            continue
        s = net_owner(net)
        if s is None:
            continue
        if seed_switches and SWITCH.search(net.getName().replace("\\", "")):
            kind = "switch_scope"
        elif isinstance(s, int) and s >= ZONE0:
            kind = "zone_scope"
        elif CELL.search(net.getName().replace("\\", "")):
            kind = "cell_scope"
        elif CFG.match(net.getName().replace("\\", "")):
            kind = "config_bit"
        else:
            kind = "host_or_glue"
        pins = net.getITerms()
        # A flattened high-fanout net can inherit the name of its first PE
        # alias (for example cells[0].*.latch.d on the shared config-data
        # bus). Do not use that alias as a region seed: the fanout is exactly
        # the case excluded from the connectivity walk below.
        if kind in ("cell_scope", "switch_scope", "zone_scope") and len(pins) > max_fanout:
            continue
        for it in pins:
            inst = it.getInst()
            if fixed(inst):
                continue
            if inst.getName() not in label:
                label[inst.getName()] = s
                direct.add(inst.getName())
                direct_kind[inst.getName()] = kind
                direct_net[inst.getName()] = net.getName()
                frontier.append(inst)
    if assign == "vote":
        # Seeds by construction: an instance whose nets name more than one
        # owner is shared, not the first owner's.
        owners = collections.defaultdict(set)
        for net in block.getNets():
            if net.getSigType() in ("POWER", "GROUND", "CLOCK"):
                continue
            s_ = net_owner(net)
            if s_ is None:
                continue
            pins = net.getITerms()
            if (CELL.search(net.getName().replace("\\", "")) or (isinstance(s_, int) and s_ >= n) or
                    (seed_switches and SWITCH.search(net.getName().replace("\\", "")))) and len(pins) > max_fanout:
                continue
            for it in pins:
                if not fixed(it.getInst()):
                    owners[it.getInst().getName()].add(s_)
        shared = set()
        for name, os_ in owners.items():
            if len(os_) > 1:
                shared.add(name)
                label.pop(name, None)
                direct.discard(name)
        inst_by_name = {i.getName(): i for i in insts}
        frontier = collections.deque()
        seeded = len(label)
        wave = [inst_by_name[n] for n in label if n in inst_by_name]
        while wave:
            votes = collections.defaultdict(collections.Counter)
            for inst in wave:
                s_ = label[inst.getName()]
                if s_ in direct_only:
                    continue
                for it in inst.getITerms():
                    net = it.getNet()
                    if net is None or net.getSigType() in ("POWER", "GROUND", "CLOCK"):
                        continue
                    pins = net.getITerms()
                    if len(pins) > max_fanout:
                        continue
                    for other in pins:
                        o = other.getInst()
                        if fixed(o) or o.getName() in label or o.getName() in shared:
                            continue
                        votes[o.getName()][s_] += 1
            wave = []
            for name, c in votes.items():
                top, k = c.most_common(1)[0]
                if k >= vote_share * sum(c.values()):
                    label[name] = top
                    if name in inst_by_name:
                        wave.append(inst_by_name[name])
                else:
                    shared.add(name)
        print(f"[INFO] mesh regions: vote assignment: {len(shared)} shared instances left unconstrained")
    seeded = len(label) if assign != "vote" else seeded
    while assign != "vote" and frontier:
        inst = frontier.popleft()
        s = label[inst.getName()]
        if s in direct_only:
            continue
        for it in inst.getITerms():
            net = it.getNet()
            if net is None or net.getSigType() in ("POWER", "GROUND", "CLOCK"):
                continue
            pins = net.getITerms()
            if len(pins) > max_fanout:
                continue
            for other in pins:
                o = other.getInst()
                if fixed(o) or o.getName() in label:
                    continue
                label[o.getName()] = s
                frontier.append(o)

    # Flattened peripheral boot data can have a pad alias. Keep the
    # upper-left guide exclusive to pad latches and edge state.
    edge = zone_of("fabric.edge_units.seen")
    if edge not in direct_only:
        edge = None
    if edge is not None:
        for name, owner in list(label.items()):
            if owner == edge:
                del label[name]
    pe_latches = collections.defaultdict(list)
    pe_state = collections.defaultdict(list)
    # Yosys flattens data registers to anonymous instances. Their Q nets
    # retain the owning tile. Never follow shared D, enable, clock or reset.
    if seed and json.loads(seed_pe_inset).get("state_percent"):
        for net in block.getNets():
            name = net.getName().replace("\\", "")
            if edge is not None and zone_of(name) == edge:
                for pin in net.getITerms():
                    inst = pin.getInst()
                    if pin.getMTerm().getName() == "Q" and not fixed(inst):
                        label[inst.getName()] = edge
                continue
            # Parameter shadows feed six sites each. Yosys can retain the
            # first consumer's name instead of the bank register's name.
            shadow = re.match(r"fabric\.array\.cell_block\[(\d+)\]\..*\.(?:param_data|core\.hdata|core\.hmask)\[", name)
            params = re.match(r"host\.playback\[(\d+)\]\.(?:params|stage\.held)\[", name)
            if shadow or params:
                bank = (int(shadow[1]) % 4) // 2 if shadow else int(params[1])
                name = f"fabric.array.island[{bank}].row[1].held"
            if name.startswith(("host.playback[", "fabric.array.island[")):
                # Flattening names held Q after the outgoing link. Return
                # links instead carry the index of their source row.
                alias = re.match(r"fabric\.array\.island\[(\d+)\]\.(command|response|inject\.link)\[(\d+)\]", name)
                if alias:
                    bank, signal, index = alias.groups()
                    row = int(index) - (signal == "command")
                    name = (f"host.playback[{bank}].site" if signal == "inject.link"
                            else f"fabric.array.island[{bank}].row[{row}].held")
                zone = zone_of(name)
                if zone is not None:
                    for pin in net.getITerms():
                        if pin.getMTerm().getName() == "Q" and not fixed(pin.getInst()):
                            label[pin.getInst().getName()] = zone
                continue
            match = re.match(r"fabric\.array\.cell_block\[(\d+)\]\.(?:programmable|paired)\.tile\.", name)
            if not match or ".latch." in name or ".param_data" in name or ".core.hdata" in name or ".core.hmask" in name:
                continue
            for pin in net.getITerms():
                inst = pin.getInst()
                if pin.getMTerm().getName() == "Q" and inst.getMaster().getName() == "sg13cmos5l_dfrbpq_1":
                    owner = int(match[1])
                    label[inst.getName()] = owner
                    pe_state[owner].append(inst)
    if seed and (rows, cols) == (3, 4):
        for inst in insts:
            if inst.getMaster().getName() != "sg13cmos5l_dlhrq_1":
                continue
            name = inst.getName()
            clean = name.replace("\\", "")
            # A pair shares its boot data. A D-net alias can name either
            # switch, but the physical route latch has exactly one owner.
            if edge is not None and zone_of(clean) == edge:
                label[name] = edge
                continue
            route = SWITCH.search(clean) if seed_switches else None
            if route:
                label[name] = n + int(route[1] or route[2])
                continue
            match = CELL.search(clean)
            if match:
                owner = int(match[1])
                label[name] = owner
                pe_latches[owner].append(inst)

    area = collections.Counter()
    direct_area = collections.Counter()
    direct_area_by_kind = collections.defaultdict(collections.Counter)
    direct_area_by_net = collections.defaultdict(collections.Counter)
    members = collections.defaultdict(list)
    for inst in insts:
        s = label.get(inst.getName())
        if isinstance(s, int):
            m = inst.getMaster()
            area[s] += m.getWidth() * m.getHeight() / dbu / dbu
            if inst.getName() in direct:
                inst_area = m.getWidth() * m.getHeight() / dbu / dbu
                direct_area[s] += inst_area
                direct_area_by_kind[s][direct_kind[inst.getName()]] += inst_area
                direct_area_by_net[s][direct_net[inst.getName()]] += inst_area
            members[s].append(inst)
    if seed:
        rng = random.Random(20261206)
        core = block.getCoreArea()
        cx0, cy0, cx1, cy1 = (core.xMin() / dbu, core.yMin() / dbu, core.xMax() / dbu, core.yMax() / dbu)
        inset = json.loads(seed_pe_inset)
        grid12 = (rows, cols) == (3, 4)
        if not grid12:
            raise click.BadParameter("GRID12 requires a 3x4 fabric")
        if seed_switches:
            missing = [p for p in range(n) if not members.get(p) or not members.get(n+p)]
            if missing:
                raise click.BadParameter(f"missing GRID12 tile or switch groups {missing}")
        px0, py0 = cx0, cy0 + inset.get("bottom", 0.0)      # PE slots: the core above the bottom band
        left0 = inset.get("left0", 0.0)
        sw = (cx1 - px0) / cols
        pos = {}
        # Slot boxes: uniform, or sized by area (a minimum share keeps
        # near-empty cells from vanishing).
        cell_area = [max(area[k], 0.25 * sum(area[j] for j in range(n)) / n) for k in range(n)]
        slot = {}
        columns = inset.get("columns")
        if columns is not None:
            if len(columns) != cols or seed_area_slots:
                raise click.BadParameter("explicit columns require one switch per tile with uniform rows")
            last = cx0
            for left, right in columns:
                if not last <= left < right <= cx1:
                    raise click.BadParameter("invalid mesh column bounds")
                last = right
        y_top = cy1 - inset.get("top", 0)
        available = y_top - py0
        if available <= 0 or y_top > cy1:
            raise click.BadParameter("invalid vertical mesh inset")
        sh = available / rows
        for r in range(rows):
            row_cells = list(range(r * cols, (r + 1) * cols))
            h = sh if not seed_area_slots else available * sum(cell_area[k] for k in row_cells) / sum(cell_area)
            x = px0 + (left0 if r == 0 else 0.0)
            rw = cx1 - x
            for col, k in enumerate(row_cells):
                w = rw / cols if not seed_area_slots else rw * cell_area[k] / sum(cell_area[j] for j in row_cells)
                if columns is not None:
                    x, right = columns[col]
                    w = right - x
                slot[k] = (x, y_top, w, h)
                x += w
            y_top -= h
        for cell in range(n):
            x0, y1, sw, sh = slot[cell]
            for inst in members[cell]:
                lo, hi = 0.5 - seed_spread / 2, 0.5 + seed_spread / 2
                pos[inst.getName()] = (x0 + rng.uniform(lo, hi) * sw, y1 - rng.uniform(lo, hi) * sh)
        # One switch per PE. Mirror the right column to leave room for its island.
        def seq(inst):
            m = inst.getMaster()
            if hasattr(m, "isSequential"):
                return m.isSequential()
            return any(t in m.getName().lower() for t in ("dff", "dfr", "dlh", "dll", "latch", "sdf"))
        sw_ids = sorted(k for k in members if isinstance(k, int) and n <= k < ZONE0)
        anchored = []
        for k in sw_ids:
            g = k - n
            sa = sum(i.getMaster().getWidth() * i.getMaster().getHeight() for i in members[k]) / dbu / dbu
            side = math.sqrt(sa / seed_switch_util)
            x, y, w, h = slot[g]
            jx, jy = x + w * (0.32 if g % cols == cols-1 else 0.68), y - h/2
            if side > min(h, w * .6):
                raise click.BadParameter(f"switch {g} does not fit its slot")
            for inst in members[k]:
                pos[inst.getName()] = (jx + rng.uniform(-0.5, 0.5) * side, jy + rng.uniform(-0.5, 0.5) * side)
            if seed_switch_anchor != "none":
                held = [i for i in members[k] if seed_switch_anchor == "all" or seq(i)]
                if not held:
                    raise click.BadParameter(f"switch {g} has no {seed_switch_anchor} anchors")
                rng.shuffle(held)
                nc = max(1, math.ceil(math.sqrt(len(held))))
                nr = max(1, math.ceil(len(held) / nc))
                for j, inst in enumerate(held):
                    rr, q = divmod(j, nc)
                    x = jx - side / 2 + side * (q + 0.5) / nc
                    y = jy + side / 2 - side * (rr + 0.5) / nr
                    x = min(max(x, cx0), cx1 - inst.getMaster().getWidth() / dbu)
                    y = min(max(y, cy0), cy1 - inst.getMaster().getHeight() / dbu)
                    pos[inst.getName()] = (x, y)
                    anchored.append(inst)
            print(f"[INFO] mesh regions: switch {g} seeded at ({jx:.0f}, {jy:.0f}) um, "
                  f"{len(members[k])} instances, {sa:.0f} um2, box {side:.0f} um, "
                  f"{len(held) if seed_switch_anchor != 'none' else 0} anchored")
        # Zones: each group starts jittered over its box; anchored cells sit on
        # a lattice over the box, FIRM through global placement.
        for z, zone in enumerate(zones):
            k = ZONE0 + z
            bx0, by0, bx1, by1 = zone["box"]
            for inst in members.get(k, []):
                pos[inst.getName()] = (rng.uniform(bx0, bx1), rng.uniform(by0, by1))
            mode = zone.get("anchor", "none")
            held = [i for i in members.get(k, []) if mode == "all" or (mode == "seq" and seq(i))]
            # Optionally hold every register and a reproducible sample of gates.
            if "gate_stride" in zone:
                stride = zone["gate_stride"]
                if mode != "all" or type(stride) is not int or stride < 1:
                    raise ValueError("gate_stride requires anchor=all and a positive integer")
                gates = [i for i in held if not seq(i)]
                random.Random(20261206).shuffle(gates)
                held = [i for i in held if seq(i)] + gates[::stride]
            rng.shuffle(held)
            # Sample after shuffling so the RNG sequence for other zones is unchanged.
            if "seq_stride" in zone:
                stride = zone["seq_stride"]
                if mode != "seq" or type(stride) is not int or stride < 1:
                    raise ValueError("seq_stride requires anchor=seq and a positive integer")
                held = held[::stride]
            if k in direct_only and not held:
                raise click.BadParameter(f"missing anchors for {zone['name']}")
            if held:
                bw, bh = bx1 - bx0, by1 - by0
                nc = max(1, round(math.sqrt(len(held) * bw / bh)))
                nr = max(1, math.ceil(len(held) / nc))
                for j, inst in enumerate(held):
                    rr, q = divmod(j, nc)
                    x = min(max(bx0 + bw * (q + 0.5) / nc, cx0), cx1 - inst.getMaster().getWidth() / dbu)
                    y = min(max(by1 - bh * (rr + 0.5) / nr, cy0), cy1 - inst.getMaster().getHeight() / dbu)
                    pos[inst.getName()] = (x, y)
                    anchored.append(inst)
            za = sum(i.getMaster().getWidth() * i.getMaster().getHeight() for i in members.get(k, [])) / dbu / dbu
            print(f"[INFO] mesh regions: zone {zone['name']}: {len(members.get(k, []))} instances, {za:.0f} um2, "
                  f"box ({bx0:.0f}, {by0:.0f})-({bx1:.0f}, {by1:.0f}), utilization {za / ((bx1 - bx0) * (by1 - by0)):.2f}, "
                  f"{len(held)} anchored ({mode})")
        # Hold a mix of configuration and working state during global placement.
        count = inset.get("anchors", 0)
        if count:
            pick = random.Random(20261206)
            for cell in range(n):
                x0, y1, w, h = slot[cell]
                cells = sorted(pe_latches[cell], key=lambda i: i.getName())
                pick.shuffle(cells)
                if len(cells) < count:
                    raise click.BadParameter(f"PE {cell} has only {len(cells)} of {count} requested anchors")
                # Keep the two instruction halves equally represented in the
                # existing anchor budget. Remaining guides cover PE-local state.
                halves = [[], []]
                other = []
                for inst in cells:
                    row = re.search(r"\.core\.instructions\.byte_q\[(\d+)\]",
                                    inst.getName().replace("\\", ""))
                    if row:
                        halves[int(row[1]) // 5].append(inst)
                    else:
                        other.append(inst)
                # A logic tile has a shared write enable per byte. Spread
                # guides over distinct bytes before taking a second bit.
                if not any(halves):
                    by_byte = {}
                    for inst in other:
                        name = inst.getName().replace("\\", "")
                        if ".paired.tile.config_.byte_q[" in name:
                            by_byte.setdefault(name.split(".stored.")[0], inst)
                    chosen = {i.getName() for i in by_byte.values()}
                    other = list(by_byte.values()) + [i for i in other if i.getName() not in chosen]
                pairs = min(count // 4, len(halves[0]), len(halves[1]))
                held = [i for pair in zip(halves[0][:pairs], halves[1][:pairs]) for i in pair]
                held += (other + halves[0][pairs:] + halves[1][pairs:])[:count-len(held)]
                percent = inset.get("state_percent", 0)
                if percent:
                    state = sorted(pe_state[cell], key=lambda i: i.getName())
                    if not state or not 0 < percent <= 100:
                        raise click.BadParameter(f"invalid state anchor selection for PE {cell}")
                    pick.shuffle(state)
                    held += state[:math.ceil(len(state) * percent / 100)]
                    pick.shuffle(held)
                print(f"[INFO] mesh regions: PE {cell} at ({x0+w/2:.0f}, {y1-h/2:.0f}) um, "
                      f"{len(held)} anchored")
                # Reserve the outer edge for the CRC and the inner edge
                # for the switch. At 349 um per column seven 12.96 um
                # registers fit across the 28% guide strip.
                nc = min(7, math.ceil(math.sqrt(len(held) * .53)))
                nr = math.ceil(len(held) / nc)
                if (.28*w/nc < max(i.getMaster().getWidth() for i in held)/dbu or
                        .68*h/nr < max(i.getMaster().getHeight() for i in held)/dbu):
                    raise click.BadParameter(f"PE {cell} guides exceed slot capacity")
                for j, inst in enumerate(held):
                    r, c = divmod(j, nc)
                    fraction = .25 + .28 * (c + .5) / nc
                    x = x0 + w * (1 - fraction if cell % cols == cols-1 else fraction)
                    y = y1 - h * (.16 + .68 * (r + .5) / nr)
                    if cell // cols == rows - 1 and "bottom_x" in inset:
                        lo, hi = inset["bottom_x"]
                        x = min(hi, max(lo, x))
                    pos[inst.getName()] = (x, y)
                    anchored.append(inst)
        # The reset synchronizer crosses the host and fabric zones. Keep its
        # private settling net short, then let detailed placement legalize both.
        meta, sync = block.findInst("reset_meta"), block.findInst("reset_sync")
        if meta or sync:
            if not (meta and sync):
                raise click.BadParameter("incomplete reset synchronizer")
            host = next((z for z in zones if z["name"] == "host"), None)
            x, y, right, top = host["box"] if host else (cx0, cy0, cx1, cy1)
            x, y = (x + right) / 2, (y + top) / 2
            pos["reset_meta"] = (x, y)
            pos["reset_sync"] = (x, y - meta.getMaster().getHeight() / dbu)
            for inst in (meta, sync):
                if inst not in anchored:
                    anchored.append(inst)
        # Unassigned logic: the mean of its seeded neighbours, a few passes
        # outward; whatever no pass reaches starts at the core centre.
        rest = [i for i in insts if i.getName() not in pos]
        for _ in range(4):
            new = {}
            for inst in rest:
                if inst.getName() in pos:
                    continue
                xs = []
                for it in inst.getITerms():
                    net = it.getNet()
                    if net is None or net.getSigType() in ("POWER", "GROUND", "CLOCK"):
                        continue
                    pins = net.getITerms()
                    if len(pins) > max_fanout:
                        continue
                    xs += [pos[o.getInst().getName()] for o in pins if o.getInst().getName() in pos]
                if xs:
                    new[inst.getName()] = (sum(x for x, _ in xs) / len(xs) + rng.uniform(-5, 5),
                                           sum(y for _, y in xs) / len(xs) + rng.uniform(-5, 5))
            pos.update(new)
        centre = ((cx0 + cx1) / 2, (cy0 + cy1) / 2)
        placed = 0
        for inst in insts:
            x, y = pos.get(inst.getName(), (centre[0] + rng.uniform(-50, 50), centre[1] + rng.uniform(-50, 50)))
            x = min(max(x, cx0), cx1 - inst.getMaster().getWidth() / dbu)
            y = min(max(y, cy0), cy1 - inst.getMaster().getHeight() / dbu)
            inst.setLocation(int(x * dbu), int(y * dbu))
            inst.setPlacementStatus("PLACED")
            placed += 1
        for inst in anchored:
            inst.setPlacementStatus("FIRM")
            odb.dbBoolProperty_create(inst, "mesh_anchor", True)
        if anchored:
            print(f"[INFO] mesh regions: {len(anchored)} PE/switch/zone instances anchored FIRM for global placement "
                  f"({seed_switch_anchor})")
        print(f"[INFO] mesh regions: seeded {placed} instances ({sum(len(members[c]) for c in range(n))} in "
              f"cell slots, {len(pos) - sum(len(members[c]) for c in range(n))} by neighbours); no regions created")
        return
    if clusters_out:
        def tcl_name(name):
            return "{" + name + "}"
        def chunks(cell):
            """Connected chunks of a cell's instances (BFS over the cell's
            low-fanout nets), each at most cluster_size instances."""
            if cluster_size <= 0:
                return [members[cell]]
            mine = {i.getName() for i in members[cell]}
            seen, out = set(), []
            for start in members[cell]:
                if start.getName() in seen:
                    continue
                seen.add(start.getName())
                chunk, queue = [start], collections.deque([start])
                while queue and len(chunk) < cluster_size:
                    inst = queue.popleft()
                    for it in inst.getITerms():
                        net = it.getNet()
                        if net is None or net.getSigType() in ("POWER", "GROUND", "CLOCK"):
                            continue
                        pins = net.getITerms()
                        if len(pins) > max_fanout:
                            continue
                        for other in pins:
                            o = other.getInst()
                            if o.getName() in mine and o.getName() not in seen and len(chunk) < cluster_size:
                                seen.add(o.getName())
                                chunk.append(o)
                                queue.append(o)
                out.append(chunk)
            return [c for c in out if len(c) > 1]
        made = covered = 0
        with open(clusters_out, "w") as f:
            f.write("# placement clusters per mesh cell (odb_mesh_regions.py --clusters-out)\n")
            for cell in range(n):
                for chunk in chunks(cell):
                    f.write("placement_cluster [list " + " ".join(tcl_name(i.getName()) for i in chunk) + "]\n")
                    made += 1
                    covered += len(chunk)
        print(f"[INFO] mesh regions: {made} placement clusters (size limit {cluster_size or 'none'}) written to "
              f"{clusters_out} ({covered} instances); no regions created")
        return
    free = sum(1 for i in insts if not isinstance(label.get(i.getName()), int))
    total = sum(m.getWidth() * m.getHeight() for m in (i.getMaster() for i in insts)) / dbu / dbu
    print(f"[INFO] mesh regions: {len(insts)} movable instances, {seeded} seeded, "
          f"{len(insts) - free} in mesh cells ({sum(area.values()):.0f} um2 of {total:.0f}), {free} unconstrained")
    for cell in range(n):
        print(f"[INFO] mesh regions: cell {cell} assigned stdcell area {area[cell]:.0f} um2, "
              f"{len(members[cell])} instances; direct seeds {direct_area[cell]:.0f} um2, "
              f"propagated {area[cell] - direct_area[cell]:.0f} um2")
        if direct_area_by_kind[cell]:
            kinds = ", ".join(f"{kind}={value:.0f}" for kind, value in
                               sorted(direct_area_by_kind[cell].items()))
            print(f"[INFO] mesh regions: cell {cell} direct seed area by source: {kinds} um2")
        for net_name, net_area in direct_area_by_net[cell].most_common(8):
            print(f"[INFO] mesh regions: cell {cell} direct seed net {net_name} accounts for "
                  f"{net_area:.0f} um2")
        # Make unexpectedly large labels auditable before a hard-fence run.
        # In particular, broad low-fanout glue can otherwise absorb a large
        # fraction of the design through the multi-source traversal above.
        largest = sorted(members[cell], key=lambda inst: (
            inst.getMaster().getWidth() * inst.getMaster().getHeight()), reverse=True)[:8]
        for inst in largest:
            master = inst.getMaster()
            inst_area = master.getWidth() * master.getHeight() / dbu / dbu
            print(f"[INFO] mesh regions: cell {cell} large instance {inst.getName()} "
                  f"master {master.getName()} area {inst_area:.1f} um2")

    if not area:
        sample = [net.getName() for net in block.getNets()][:: max(1, block.getNets().__len__() // 40)][:40]
        print("[ERROR] mesh regions: no instance was assigned to a mesh cell; sample net names:")
        for name in sample:
            print("    " + name)
        raise SystemExit(1)
    core = block.getCoreArea()
    cx0, cy0, cx1, cy1 = (core.xMin() / dbu, core.yMin() / dbu, core.xMax() / dbu, core.yMax() / dbu)
    blockages = [(i.getBBox().xMin() / dbu, i.getBBox().yMin() / dbu, i.getBBox().xMax() / dbu,
                  i.getBBox().yMax() / dbu) for i in block.getInsts() if i.getMaster().isBlock()]
    blockages += [(b.getBBox().xMin() / dbu, b.getBBox().yMin() / dbu, b.getBBox().xMax() / dbu,
                   b.getBBox().yMax() / dbu) for b in block.getBlockages()]

    def overlap(a, b):
        w = min(a[2], b[2]) - max(a[0], b[0])
        h = min(a[3], b[3]) - max(a[1], b[1])
        return max(w, 0) * max(h, 0)

    # The regions are fences: instances outside every region (host, streams,
    # word-network glue) may only use the channels. LibreLane's global placer
    # charges the full GPL_BLOCKAGES area to every region (confirmed by
    # GPL-0017 on run 3016246), even when a rectangle is elsewhere on die.
    # The custom GPL blockage rectangles are added in a later flow step, after
    # this step creates regions. Keep them out of this removal pass; the
    # configured GPL_BLOCKAGES are charged explicitly in the capacity model.
    free_area = total - sum(area.values())
    core_area = (cx1 - cx0) * (cy1 - cy0)
    core_box = (cx0, cy0, cx1, cy1)
    # Global placement reserves fixed standard-cell area in each region as
    # well as macro/placement blockage area. Count actual fixed-cell overlap
    # in each candidate box and the full GPL blockage charge for every region.
    fixed_cells = []
    for inst in block.getInsts():
        master = inst.getMaster()
        if master.isBlock() or not fixed(inst):
            continue
        bbox = inst.getBBox()
        rect = (bbox.xMin() / dbu, bbox.yMin() / dbu,
                bbox.xMax() / dbu, bbox.yMax() / dbu)
        if rect[2] <= rect[0] or rect[3] <= rect[1]:
            continue
        inst_area = master.getWidth() * master.getHeight() / dbu / dbu
        fixed_cells.append((inst.getName(), rect, inst_area))
    fixed_total_area = sum(item[2] for item in fixed_cells)
    gpl_rects = [[float(v) for v in rect] for rect in json.loads(gpl_blockages)]
    def union_area(rects, clip):
        clipped = []
        for rect in rects:
            x0, y0 = max(clip[0], rect[0]), max(clip[1], rect[1])
            x1, y1 = min(clip[2], rect[2]), min(clip[3], rect[3])
            if x1 > x0 and y1 > y0:
                clipped.append((x0, y0, x1, y1))
        xs = sorted({x for rect in clipped for x in (rect[0], rect[2])})
        area = 0.0
        for x0, x1 in zip(xs, xs[1:]):
            intervals = sorted((r[1], r[3]) for r in clipped if r[0] < x1 and r[2] > x0)
            if not intervals:
                continue
            y0, y1 = intervals[0]
            covered_y = 0.0
            for lo, hi in intervals[1:]:
                if lo > y1:
                    covered_y += y1 - y0
                    y0, y1 = lo, hi
                else:
                    y1 = max(y1, hi)
            covered_y += y1 - y0
            area += (x1 - x0) * covered_y
        return area

    all_blockages = blockages + gpl_rects
    blocked = union_area(blockages, core_box)
    gpl_blockage_area = union_area(gpl_rects, core_box)
    total_blocked = union_area(all_blockages, core_box)
    INFLATE_IN, INFLATE_OUT = 1.16, 1.26
    print(f"[INFO] mesh regions: core {core_area:.0f} um2, blocked {blocked:.0f} um2, "
          f"fixed stdcell area {fixed_total_area:.0f} um2 ({len(fixed_cells)} instances), "
          f"GPL blockage area {gpl_blockage_area:.0f} um2 across core ({len(gpl_rects)} rectangles), "
          f"cells {sum(area.values()):.0f} um2, outside {free_area:.0f} um2")

    def layout(m, cw, rh):
        gy1 = cy1 - reserve_top                  # the grid's top; above it, the reserved strip
        ys = [gy1]
        for h in rh:
            ys.append(ys[-1] - (gy1 - cy0) * h / sum(rh))
        boxes = {}
        for r in range(rows):
            row_widths = cw[r] if row_flex else cw
            xs = [cx0]
            for w in row_widths:
                xs.append(xs[-1] + (cx1 - cx0) * w / sum(row_widths))
            for c in range(cols):
                boxes[r * cols + c] = (xs[c] + m, ys[r + 1] + m,
                                       xs[c + 1] - m, ys[r] - m)
        boxa = {k: (b[2] - b[0]) * (b[3] - b[1]) if b[2] > b[0] and b[3] > b[1] else 1.0 for k, b in boxes.items()}
        fixed_overlap = {
            k: sum(overlap(b, rect) for _, rect, _ in fixed_cells)
            for k, b in boxes.items()
        }
        avail = {k: max(1.0, boxa[k] - union_area(blockages, b)
                 - (gpl_blockage_area if charge_gpl_blockages else union_area(gpl_rects, b))
                 - fixed_overlap[k])
                 for k, b in boxes.items()}
        util = {k: INFLATE_IN * area[k] / avail[k] for k in boxes}
        # Empty PE slots have no placement group/region below, so their boxes
        # remain available to host, stream and glue logic. Only subtract the
        # boxes actually fenced around assigned mesh-cell instances.
        fenced_area = sum(boxa[k] for k in boxes if members[k])
        fixed_in_regions = sum(fixed_overlap[k] for k in boxes if members[k])
        fixed_outside = max(0.0, fixed_total_area - fixed_in_regions)
        outside = core_area - blocked - gpl_blockage_area - fenced_area - fixed_outside
        return boxes, avail, util, outside, fixed_overlap

    limit = cell_limit                           # a cell region, on the placer's accounting (GPL-0301 at 1.0)
    # Seed dimensions from cell demand; exact local blockage overlap is
    # accounted by layout() for each candidate geometry.
    fixed_share = (fixed_total_area + gpl_blockage_area * bool(charge_gpl_blockages) *
                   sum(bool(members[k]) for k in range(n))) / max(
                       1, sum(bool(members[k]) for k in range(n)))
    demand = {k: fixed_share + INFLATE_IN * area[k] / limit for k in range(n)}
    cw = [float(max(math.sqrt(demand[r * cols + c]) for r in range(rows)))
          for c in range(cols)]
    rh = [float(max(math.sqrt(demand[r * cols + c]) for c in range(cols)))
          for r in range(rows)]
    best = None
    margins = [margin + k for k in range(0, 40)]
    if geometry_search:
        rng = random.Random(20261204)
        # Coordinate search over the six column widths and three row heights.
        # Pair transfers preserve the core dimensions while allowing the
        # high-demand PE regions to grow independently of lightly loaded ones.
        # Multiple deterministic starts avoid relying on one local optimum of
        # this non-convex, obstruction-aware geometry problem.
        for m in margins:
            if row_flex:
                base_rows = []
                for r in range(rows):
                    weights = [math.sqrt(max(1.0, demand[r * cols + c])) for c in range(cols)]
                    base_rows.append(weights)
                starts = [(base_rows, rh[:]), ([[1.0] * cols for _ in range(rows)], [1.0] * rows)]
            else:
                starts = [(cw[:], rh[:]), ([1.0] * cols, [1.0] * rows)]
            for _ in range(4):
                random_widths = [[rng.expovariate(1.0) + 0.2 for _ in range(cols)]
                                 for _ in range(rows)] if row_flex else [rng.expovariate(1.0) + 0.2
                                                                          for _ in range(cols)]
                starts.append((random_widths, [rng.expovariate(1.0) + 0.2 for _ in range(rows)]))
            for start_cw, start_rh in starts:
                scw = [v[:] for v in start_cw] if row_flex else start_cw[:]
                srh = start_rh[:]

                def evaluate(xw, yh):
                    bx, av, ut, outside_area, _ = layout(m, xw, yh)
                    worst_local = max((ut[k] for k in range(n) if members[k]), default=0.0)
                    outside_util = INFLATE_OUT * free_area / outside_area if outside_area > 0 else float("inf")
                    value = max(worst_local / limit, outside_util / target)
                    return value, bx, av, worst_local, outside_util

                for step in (0.20, 0.10, 0.05, 0.025, 0.0125, 0.00625, 0.003125):
                    for _ in range(12):
                        changed = False
                        group_sizes = ([cols] * rows if row_flex else [cols]) + [rows]
                        for group_index, group_size in enumerate(group_sizes):
                            for a in range(group_size):
                                for b in range(a + 1, group_size):
                                    current = evaluate(scw, srh)[0]
                                    chosen = None
                                    if row_flex and group_index < rows:
                                        dims = scw[group_index]
                                    else:
                                        dims = srh if group_index == len(group_sizes) - 1 else scw
                                    total = sum(dims)
                                    delta = step * total
                                    for src, dst in ((a, b), (b, a)):
                                        if dims[src] - delta <= 0:
                                            continue
                                        trial_w = [v[:] for v in scw] if row_flex else scw[:]
                                        trial_h = srh[:]
                                        if row_flex and group_index < rows:
                                            target_dims = trial_w[group_index]
                                        else:
                                            target_dims = trial_h if group_index == len(group_sizes) - 1 else trial_w
                                        target_dims[src] -= delta
                                        target_dims[dst] += delta
                                        score = evaluate(trial_w, trial_h)[0]
                                        if score + 1e-9 < current and (chosen is None or score < chosen[0]):
                                            chosen = (score, trial_w, trial_h)
                                    if chosen is not None:
                                        _, scw, srh = chosen
                                        changed = True
                        if not changed:
                            break
                score, boxes, avails, worst, fu = evaluate(scw, srh)
                print(f"[INFO] mesh regions: area-aware channel {2 * m:.0f} um: "
                      f"worst cell region {worst:.2f}, outside logic {fu:.2f}, score {score:.3f}")
                if best is None or score < best[0]:
                    best = (score, m, boxes, avails, worst, fu)
    else:
        for m in margins:
            for _ in range(60):                  # balance on the free area at this channel width
                boxes, avails, util, outside, _ = layout(m, cw, rh)
                mean = sum(util.values()) / len(util)
                for c in range(cols):
                    cw[c] *= (max(util[r * cols + c] for r in range(rows)) / mean) ** 0.3
                for r in range(rows):
                    rh[r] *= (max(util[r * cols + c] for c in range(cols)) / mean) ** 0.3
            boxes, avails, util, outside, _ = layout(m, cw, rh)
            worst = max(util.values())
            fu = INFLATE_OUT * free_area / outside if outside > 0 else float("inf")
            score = max(fu / target, worst / limit)
            print(f"[INFO] mesh regions: channel {2 * m:.0f} um: worst cell region {worst:.2f}, outside logic {fu:.2f}")
            if best is None or score < best[0]:
                best = (score, m, boxes, avails, worst, fu)
            if fu <= target and worst <= limit:
                break
            if fu <= target:
                break                            # wider channels only fill the cells more
    _, margin, boxes, avails, worst, fu = best
    if best[0] > 1.0 or best[4] > limit or best[5] > target:
        print("[ERROR] mesh regions: no channel width fits the cells and the outside logic on the placer's "
              f"accounting (best cell utilization {best[4]:.2f}/{limit:.2f}, "
              f"outside utilization {best[5]:.2f}/{target:.2f}); refusing infeasible fences")
        raise SystemExit(1)
    print(f"[INFO] mesh regions: chose channel {2 * margin:.0f} um: worst cell region {worst:.2f}, "
          f"outside logic {fu:.2f} of its channels" + ("  OVER LIMITS" if best[0] > 1 else ""))
    made = 0
    for r in range(rows):
        for c in range(cols):
            cell = r * cols + c
            box = boxes[cell]
            avail = avails[cell]
            util = INFLATE_IN * area[cell] / avail if avail > 0 else float("inf")
            fixed_area = sum(overlap(box, rect) for _, rect, _ in fixed_cells)
            print(f"[INFO] cell {cell} (row {r}, col {c}): {len(members[cell])} instances, {area[cell]:.0f} um2, "
                  f"box ({box[0]:.1f}, {box[1]:.1f})-({box[2]:.1f}, {box[3]:.1f}), "
                  f"fixed overlap {fixed_area:.0f} um2, movable capacity {avail:.0f} um2, "
                  f"GPL utilization estimate {util:.2f}" + ("  OVERFULL" if util > limit else ""))
            if not members[cell]:
                continue
            region = odb.dbRegion_create(block, f"mesh_cell_{cell}")
            odb.dbBox_create(region, *(int(round(v * dbu)) for v in box))
            try:
                region.setRegionType(odb.dbRegionType(odb.dbRegionType.INCLUSIVE))
            except Exception:
                pass
            if hasattr(odb, "dbGroup_create"):
                group = odb.dbGroup_create(region, f"mesh_cell_{cell}")
                for inst in members[cell]:
                    group.addInst(inst)
            else:
                for inst in members[cell]:
                    region.addInst(inst)
            made += 1
    print(f"[INFO] mesh regions: {made} regions created (target utilization {target}, channel {2 * margin} um)")


if __name__ == "__main__":
    regions()

"""Compare OpenROAD DEF snapshots before and after physical optimizations."""

import re
from collections import Counter


HOLD_MASTERS = {
    "sg13cmos5l_dlygate4sd3_1",
    "sg13cmos5l_dlygate4sd2_1",
    "sg13cmos5l_buf_1",
}


def read_def(path):
    text = path.read_text()
    components = text.split("\nCOMPONENTS ", 1)[1].split("END COMPONENTS", 1)[0]
    instances = dict(re.findall(r"^    - (\S+) (.+)$", components, re.MULTILINE))
    if len(instances) != int(components.split()[0]):
        raise ValueError("incomplete DEF component list")
    nets = text.split("\nNETS ", 1)[1].split("END NETS", 1)[0]
    signals = {}
    for record in nets.split("\n    - ")[1:]:
        # Coordinates in ROUTED sections also look like terminal pairs.
        pins = record.split(" +", 1)[0]
        signals[record.split()[0]] = sorted(re.findall(r"\( (\S+) (\S+) \)", pins))
    if len(signals) != int(nets.split()[0]):
        raise ValueError("incomplete DEF signal net list")
    return instances, signals


def snapshot(path):
    instances, signals = read_def(path)
    ordinary, drivers, loads = {}, {}, Counter()
    for name, pins in signals.items():
        high = [
            n
            for n, pin in pins
            if pin == "L_HI" and instances.get(n, "").startswith("sg13cmos5l_tiehi ")
        ]
        resets = [n for n, pin in pins if pin == "RESET_B"]
        if len(high) != 1 or not resets or len(pins) != 1 + len(resets):
            ordinary[name] = pins
            continue
        if len(resets) > 2 or high[0] in drivers:
            raise ValueError(f"invalid local tie driver on {name}")
        drivers[high[0]] = set(resets)
        loads.update(resets)
    return instances, ordinary, drivers, loads


def audit_ties(before, after):
    prior, signals, old, loads = snapshot(before)
    current, updated, new, sinks = snapshot(after)
    if signals != updated or sinks != loads or not loads or max(loads.values()) != 1:
        raise ValueError("signal connectivity or reset coverage changed")
    if not new.keys() <= old.keys() or any(
        not old[n] <= targets for n, targets in new.items()
    ):
        raise ValueError("moved a retained reset tie or introduced a driver")
    for name in old.keys() - new.keys():
        del prior[name]
    if prior != current:
        raise ValueError("changed cells or placement outside deleted high ties")
    print(
        f"Verified {len(loads)} inactive resets, removed {len(old) - len(new)} local ties"
    )


def collapse(signals, buffers):
    """Identify A and X on the buffers being removed and join their nets."""
    terminals, ports = {}, {}
    for net, pins in signals.items():
        terminals[net] = []
        for name, pin in pins:
            if name not in buffers:
                terminals[net].append((name, pin))
            elif pin not in ("A", "X") or (name, pin) in ports:
                raise ValueError(f"invalid buffer pin {name}/{pin}")
            else:
                ports[name, pin] = net
    if len(ports) != 2 * len(buffers):
        raise ValueError("disconnected buffer cell")
    parents = {ports[n, "X"]: ports[n, "A"] for n in buffers}
    if len(parents) != len(buffers):
        raise ValueError("multiple buffer drivers")
    for net in parents:
        root, seen = net, set()
        while root in parents:
            if root in seen:
                raise ValueError("buffer loop")
            seen.add(root)
            root = parents[root]
        terminals[root].extend(terminals.pop(net))
    return terminals


def audit_fanout(before, after, max_loads=8):
    cells, signals = read_def(before)
    kept, updated = read_def(after)
    removed = cells.keys() - kept.keys()
    for name in removed:
        if not re.fullmatch(r"fanout[0-9]+", name) or cells.pop(name).split()[0] != "sg13cmos5l_buf_1":
            raise ValueError(f"unexpected deleted cell {name}")
    if cells != kept:
        raise ValueError("fanout pruning changed a retained cell or placement")
    merged = collapse(signals, removed)
    if updated != {name: sorted(pins) for name, pins in merged.items()}:
        raise ValueError("fanout pruning changed connectivity")
    for name, pins in updated.items():
        if pins != signals[name] and len(pins) > max_loads + 1:
            raise ValueError(f"too many loads on {name}")
    print(f"Verified {len(removed)} fanout buffer removals")


def collapse_hold(path):
    """Compare terminal connectivity through non-inverting hold buffers."""
    instances, signals = read_def(path)
    cells = {name: info.split()[0] for name, info in instances.items()}
    holds = {name for name in cells if re.fullmatch(r"hold[0-9]+", name)}
    for name in holds:
        if cells.pop(name) not in HOLD_MASTERS:
            raise ValueError(f"unexpected hold cell type at {name}")
    terminals = collapse(signals, holds)
    return cells, Counter(tuple(sorted(pins)) for pins in terminals.values())


def audit_hold(before, after):
    cells, nets = collapse_hold(before)
    if (cells, nets) != collapse_hold(after):
        raise ValueError("hold optimization changed functional connectivity")
    print(
        f"Verified connectivity through hold cells for {len(cells)} retained instances"
    )


def audit_reset_chain(path):
    """After CTS only noninverting hold cells may separate the reset flops."""
    cells, nets = read_def(path)
    if not {"reset_meta", "reset_sync"}.intersection(cells):
        return  # Earlier layouts predate the two-stage synchronizer.
    if not {"reset_meta", "reset_sync"} <= cells.keys():
        raise ValueError("incomplete reset synchronizer")
    drivers = {}
    for name, pins in nets.items():
        for pin in pins:
            if pin == ("reset_meta", "Q") or (pin[1] == "X" and pin[0].startswith("hold")):
                if pin in drivers:
                    raise ValueError(f"duplicate reset or hold driver {pin}")
                drivers[pin] = name

    driver = ("reset_meta", "Q")
    chain = []
    while True:
        name = drivers.get(driver)
        if not name or name in chain or len(nets[name]) != 2:
            raise ValueError("reset synchronizer path must be private and acyclic")
        chain.append(name)
        sink, port = next(pin for pin in nets[name] if pin != driver)
        if (sink, port) == ("reset_sync", "D"):
            break
        if (
            port != "A"
            or not re.fullmatch(r"hold[0-9]+", sink)
            or sink not in cells
            or cells[sink].split()[0] not in HOLD_MASTERS
        ):
            raise ValueError(f"unexpected cell on reset synchronizer path {sink}")
        driver = (sink, "X")

    lengths = path.parent / "lengths.rpt"
    detail = ""
    if lengths.exists():
        wire = {}
        for line in lengths.read_text().splitlines():
            fields = line.split()
            if len(fields) >= 3 and fields[0] == "grt:" and fields[1] in chain:
                wire[fields[1]] = float(fields[2])
        if wire.keys() == set(chain):
            detail = f", {sum(wire.values()):.2f} um estimated global wirelength"
    print(f"Verified private reset path at {path.parent.name}, hold cells {len(chain)-1}{detail}")

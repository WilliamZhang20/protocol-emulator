"""Generate placement-only configs from a flow-ready switch-grid config."""
import argparse
import json
from pathlib import Path


def configs(base):
    yield "ctl", base
    for name in ("split", "reverse", "shared", "near", "fifo", "compact", "aligned"):
        cfg = dict(base)
        zones = json.loads(cfg["MESH_SEED_ZONES"])
        service = next(i for i,z in enumerate(zones) if z["name"] == "service")
        boxes = [[420,4,710,124], [1030,4,1320,124]]
        if name == "reverse":
            boxes.reverse()
        elif name == "shared":
            boxes = [[530,4,1210,124]] * 2
        elif name == "near":
            boxes = [[590,4,850,124], [890,4,1150,124]]
        elif name == "compact":
            boxes = [[420,4,594,124], [1146,4,1320,124]]
        elif name == "aligned":
            cfg["MESH_SEED_PE_INSET"] = json.dumps(dict(bottom=124,left0=160))
        for i, suffix in enumerate(("", "2")):
            match = r"^fabric\.(reader|writer)" + suffix + r"\."
            if name == "fifo":
                match += "fifo"
            # Zone matching is first-match. Leave arbitration, packet logic
            # and the word network in the existing unanchored service strip.
            zones.insert(service+i, dict(name=f"dma{i+1}", match=match,
                                         box=boxes[i], anchor="seq"))
        cfg["MESH_SEED_ZONES"] = json.dumps(zones)
        if name == "split":
            split = cfg
        yield name, cfg

    # Controls for the inset and pin zone. Only configs with nonzero
    # anchors require the experimental patch to the sandbox plugin.
    for tag, count, left, bottom, pin in [
        ("free", 0, 0, 124, "none"), ("flat", 0, 0, 0, "seq"),
        ("low", 0, 0, 50, "seq"), ("f12", 12, 0, 124, "none"),
        *((f"a{k}", k, 450, 124, "seq") for k in (4,12,24,36)),
        *((f"l{k}", k, 160, 124, "seq") for k in (12,24,36,48)),
    ]:
        cfg = dict(split)
        zones = json.loads(cfg["MESH_SEED_ZONES"])
        next(z for z in zones if z["name"] == "pins")["anchor"] = pin
        cfg.update(MESH_SEED_ZONES=json.dumps(zones),
                   MESH_SEED_PE_INSET=json.dumps(dict(left0=left,bottom=bottom,anchors=count)))
        yield tag, cfg
        if tag in ("l24", "l36", "l48", "a24"):
            for mode, prefix in (("fifo", "f"), ("seed", "s"), ("count", "c")):
                if mode != "fifo" and tag not in ("l36", "l48"):
                    continue
                subzones = json.loads(cfg["MESH_SEED_ZONES"])
                for z in subzones:
                    if z["name"] not in ("dma1", "dma2"):
                        continue
                    if mode == "seed":
                        z["anchor"] = "none"
                    elif mode == "fifo":
                        z["match"] += "fifo"
                    else:
                        z["match"] += "(remaining|count|rd|wr|inflight)"
                yield prefix+tag.removeprefix("l"), dict(cfg, MESH_SEED_ZONES=json.dumps(subzones))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("base",type=Path)
    ap.add_argument("out",type=Path)
    args = ap.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    for tag, cfg in configs(json.loads(args.base.read_text())):
        with (args.out/f"config_{tag}.json").open("x") as f:
            json.dump(cfg,f,indent=2)

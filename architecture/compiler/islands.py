"""Lower the two bank-local DMA and temporal integrity interfaces."""

from dataclasses import dataclass, field

from architecture.crc.isa import Phase, assemble
from architecture.interconnect.fabric import EDGE, RETURNS

DMA = ("tx_advance", "rx_capture", "rx_data")
CRC = ("data", "data1", "enable", "enable1", "end", "ack", "shift")
SIDES = ("west", "east")


@dataclass
class Islands:
    controls: dict = field(default_factory=dict)
    words: dict = field(default_factory=dict)
    direct: set = field(default_factory=set)
    enabled: set = field(default_factory=set)

    def validate_source(self, ref):
        if isinstance(ref, str) and (ref not in EDGE or ref not in self.enabled):
            raise ValueError(f"unknown or disabled edge source {ref}")

    def emit(self, image, selectors):
        for site, word in self.words.items():
            base = 64 * site
            for i in range(7):
                code = RETURNS[site].index(selectors[site, 9 + i])
                word |= code << (48 + 4 * i)
            image[base + 38 : base + 48] = word.to_bytes(10, "little")
            dma = site - 4
            routes = sum(RETURNS[dma].index(selectors[dma, 9 + i]) << (4 * i) for i in range(3))
            image[base + 54 : base + 56] = routes.to_bytes(2, "little")


def plan(spec, endpoints, pages):
    result = Islands()
    if not isinstance(spec, dict) or set(spec) - set(SIDES):
        raise ValueError("unknown island")
    paired = []
    for b, side in enumerate(SIDES):
        cfg = spec.get(side, {})
        if side not in spec:
            continue
        if not isinstance(cfg, dict) or not cfg:
            raise ValueError(f"invalid {side} island configuration")
        if set(cfg) - set(DMA) - {"crc"}:
            raise ValueError(f"unknown {side} DMA control")
        tx, rx = "tx_advance" in cfg, "rx_capture" in cfg
        if rx != ("rx_data" in cfg):
            raise ValueError("direct RX needs both capture and data")
        crc = cfg.get("crc", {})
        if not isinstance(crc, dict) or ("crc" in cfg and not crc.get("phases")):
            raise ValueError("missing CRC phases")
        if set(crc) - set(CRC) - {"phases", "observe"}:
            raise ValueError("unknown CRC control")
        observe = crc.get("observe", "read")
        if observe not in ("read", "write"):
            raise ValueError("invalid CRC observation direction")
        try:
            phases = [Phase(**p) for p in crc.get("phases", [])]
        except TypeError as exc:
            raise ValueError("invalid CRC phase") from exc
        for phase in phases:
            if any(
                value not in (False, True)
                for value in (phase.retain, phase.verify, phase.paired, phase.alternate)
            ):
                raise ValueError("invalid CRC flag")
        if any(p.source == 0 for p in phases):
            writing = observe == "write"
            if not (rx if writing else tx) and endpoints[2 * b + int(writing)] is None:
                raise ValueError(f"{side} CRC has no DMA {observe} stream")
        if any(p.paired for p in phases):
            paired.append(side)
        if b and pages and (rx or (observe == "write" and any(p.source == 0 for p in phases))):
            raise ValueError("east page mode conflicts with direct or observed writes")
        for i, active in enumerate((tx, rx)):
            if active:
                if endpoints[2 * b + i] is not None:
                    raise ValueError(f"{side} DMA already bound to a mailbox")
                result.direct.add(("reader", "writer")[i] + ("2" if b else ""))
        for active, names in (
            (tx, ("tx_data", "tx_valid")),
            (rx, ("rx_room",)),
            (crc, ("crc_data", "crc_pending", "crc_fault")),
        ):
            if active:
                result.enabled.update(f"{side}.{name}" for name in names)
        site = 8 + 3 * b
        word = assemble(*phases, table=True) if crc else 0
        flags = bool(crc) | (observe == "write") << 1 | tx << 2 | rx << 3
        result.words[site] = word | flags << 76
        for dst, fields, settings in ((site - 4, DMA, cfg), (site, CRC, crc)):
            for i, name in enumerate(fields):
                ref = settings.get(name, 0)
                if isinstance(ref, (tuple, list)):
                    if (
                        len(ref) != 2
                        or not isinstance(ref[0], (int, str))
                        or type(ref[1]) is not int
                    ):
                        raise ValueError("invalid edge tap")
                    ref = str(ref[0]), ref[1]
                elif not isinstance(ref, (str, int)):
                    raise ValueError("invalid edge source")
                result.controls[dst, 9 + i] = ref
    if len(paired) == 1:
        raise ValueError("paired CRC requires a paired phase on both islands")
    for ref in result.controls.values():
        result.validate_source(ref)
    return result

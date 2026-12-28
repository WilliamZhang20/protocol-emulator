"""Unplaced protocol operations. Actor numbers are independent of physical sites."""

from collections import Counter
from dataclasses import dataclass, field


@dataclass
class Program:
    sources: dict
    timers: dict = field(default_factory=dict)
    serial: dict = field(default_factory=dict)
    logic: dict = field(default_factory=dict)
    endpoints: list = field(default_factory=lambda: [None] * 4)
    pages: list = field(default_factory=list)
    pads: list = field(default_factory=list)
    io: int = 0
    crc_mode: int = 0
    crc_poly: int = 0
    crc_residue: int = 0
    aux_poly: int = 0
    aux_residue: int = 0
    crc_inputs: tuple = ()
    flags: int = 0
    match_bytes: bytes = bytes(2)
    filter_gate: object = None
    filter_capture: object = None
    operation: dict = None
    islands: dict = field(default_factory=dict)

    def consumers(self):
        uses = Counter(pin for pins in self.sources.values() for pin in pins)
        uses.update((str(cell), index) for _, cell, index in self.pads)
        return uses

    def ownership(self):
        if len(self.endpoints) != 4:
            raise ValueError("expected two reader/writer pairs")
        home = {}
        for i, cell in enumerate(self.endpoints):
            if cell is None:
                continue
            if cell not in self.serial or home.setdefault(cell, i // 2) != i // 2:
                raise ValueError("endpoint conflict")
        if self.pages:
            if len(self.pages) != 1 or self.endpoints[3] is None or self.pages[0] in self.endpoints:
                raise ValueError("invalid page assignment")
            home[self.pages[0]] = 1
        return home

    @classmethod
    def from_dict(cls, fields):
        def ref(value):
            return tuple(value) if isinstance(value, list) else value

        data = fields.copy()
        for name in ("sources", "timers", "serial", "logic"):
            data[name] = {int(k): v for k, v in fields.get(name, {}).items()}
        data["sources"] = {k: list(map(ref, pins)) for k, pins in data["sources"].items()}
        data["match_bytes"] = bytes(fields.get("match_bytes", (0, 0)))
        data["crc_inputs"] = tuple(map(ref, fields.get("crc_inputs", ())))
        for key in ("filter_gate", "filter_capture"):
            data[key] = ref(fields.get(key))
        return cls(**data)


def programs(path):
    """Read independent named programs and their host interfaces."""
    import json
    import re

    seen = set()
    with path.open() as src:
        for line in src:
            obj = json.loads(line)
            name = obj["name"]
            if not re.fullmatch(r"[a-zA-Z0-9_-]+", name) or name in seen:
                raise ValueError(f"invalid or repeated program name {name!r}")
            seen.add(name)
            yield name, Program.from_dict(obj["program"]), obj["interface"], obj.get("sha256")
    if not seen:
        raise ValueError(f"empty program set {path}")

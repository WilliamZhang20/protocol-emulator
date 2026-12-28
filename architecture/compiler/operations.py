"""Expand a standalone stream operation into the normal GRID12 placement inputs."""

from architecture.compiler.alternating import transmitter as alternating
from architecture.compiler.framing import transmitter
from architecture.compiler.program import Program
from architecture.compiler.pulse_pair import receiver
from architecture.compiler.pulse_width import sensor


def expand(program, interface, profile):
    if program != Program({}, operation=program.operation, islands=program.islands) or profile:
        raise ValueError("stream operations require an independent program")
    if interface.get("narrow") or interface.get("functions"):
        raise ValueError("stream operations require the wide host link and no host steps")
    if not isinstance(program.operation, dict) or "op" not in program.operation:
        raise ValueError("missing stream operation name")
    options = dict(program.operation)
    op = options.pop("op")
    if op == "actors":
        from architecture.compiler.mapping import Actor, logic
        from architecture.logic.isa import encode
        from architecture.pe.isa import Step

        actors = []
        for entry in options["actors"]:
            if entry["role"] == "L":
                inputs = [tuple(x) if isinstance(x, list) else x for x in entry["inputs"]]
                actors.append(logic(entry["name"], inputs, [encode(**x) for x in entry["luts"]]))
            else:
                fields = dict(entry)
                fields["program"] = tuple(Step(**x) for x in entry["program"])
                fields["events"] = tuple((k, tuple(v) if isinstance(v,list) else v)
                                         for k,v in fields.get("events", ()))
                for name in ("clear", "data", "sample"):
                    if isinstance(fields.get(name), list):
                        fields[name] = tuple(fields[name])
                actors.append(Actor(**fields))
        units = options["io"]
        if len(units) == 2 and isinstance(units[0], int):
            units = [units]  # Single-unit manifests.
        if not 1 <= len(units) <= 4:
            raise ValueError("expected one to four I/O units")
        io = 0
        for i,(inputs,outputs) in enumerate(units):
            if not 0 <= inputs < 1<<40 or not 0 <= outputs < 1<<36:
                raise ValueError("invalid I/O unit fields")
            io |= (inputs | outputs << 40) << (80*i)
        return actors, io, options["pads"], options["endpoints"], options["formats"]
    endpoints = [None] * 4
    if op == "pulse_pair_rx":
        if interface.get("streams") or interface.get("dma_buffers"):
            raise ValueError("pulse pair checker has no DMA streams")
        if options.keys() - {"pins", "first", "second"}:
            raise ValueError("unknown pulse pair option")
        actors, io, pads = receiver(**options)
        return actors, io, pads, endpoints, {}
    if op not in ("alternating_tx", "pulse_width_tx", "biphase_tx"):
        raise ValueError(f"unknown stream operation {op!r}")
    if interface.get("streams") != {"payload": {"port": "reader"}} or set(
        interface.get("dma_buffers", {})
    ) != {"reader"}:
        raise ValueError("framed TX requires one raw payload reader")
    endpoints[0] = "payload"
    if op != "biphase_tx" and options:
        raise ValueError(f"unexpected {op} options")
    if op == "alternating_tx":
        if interface.get("clock_hz") != 50_000_000:
            raise ValueError("alternating TX requires 50 MHz")
        io = (49 << 40) | (51 << 46) | (1 << 58) | (1 << 70)
        return list(alternating()), io, [(52, "pads", 0), (64, "pads", 1)], endpoints, {"payload": 0x40}
    if op == "pulse_width_tx":
        if (
            interface.get("clock_hz") != 1_000_000
            or interface["dma_buffers"]["reader"].get("bytes") != 4
        ):
            raise ValueError("pulse-width TX requires 1 MHz and a four-byte buffer")
        return (
            list(sensor()),
            1 << 40,
            [(52, "control", 2), (58, "reply", 1)],
            endpoints,
            {"payload": 0x41},
        )

    pin = options.pop("pin", 0)
    if type(pin) is not int or pin not in (0, 1, 2, 3):
        raise ValueError("expected a wide-link GPIO")
    allowed = {"half_period", "preamble", "checksum", "parity", "polynomial"}
    if "half_period" not in options or options.keys() - allowed:
        raise ValueError("invalid biphase TX options")
    io = ((17 | (pin << 1)) << 40) | (1 << 58)
    formats = {"payload": 0x41}  # TX only, LSB first
    return list(transmitter(**options)), io, [(52, "line", 0)], endpoints, formats

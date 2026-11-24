"""Extract per-protocol fabric requirements from the 8x4 design's programs.

Runs every program builder in vendor_8x4/cocotb_tests/protocols.py (a frozen
snapshot of origin/arch/spatial8x4 @ 88c0237) with a recording Px8, and
writes one requirement file per program to requirements/.

What is recorded is what the 8x4 program *allocates and does*, not what the
protocol minimally needs: a different mapping could use fewer resources.
Config written after arm() is treated as runtime (per-phase) reconfiguration.
Run with the project .venv python (cocotb must import).
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "vendor_8x4"))

from cocotb_tests import fabric as F          # noqa: E402
from cocotb_tests import protocols as P       # noqa: E402

SOURCE = "origin/arch/spatial8x4@88c0237 test/cocotb_tests/protocols.py"

# Representative arguments, taken from the 8x4 cocotb tests.
PROGRAMS = {
    "uart_full_duplex": ("uart", lambda: P.uart_full_duplex(24)),
    "uart_dual_transmit": ("uart", lambda: P.uart_dual_transmit((24, 40), (1, 5))),
    "uart_receiver_parity": ("uart", lambda: P.uart_receiver(24, parity=1)),
    "uart_framed_burst_loop": ("uart", lambda: P.framed_burst_loop(24, 3)),
    "uart_packet_link": ("uart+framing", lambda: P.uart_packet_link(24, F.HDLC_CODES, prepend=True)),
    "uart_idle_framed_receiver": ("uart+framing", lambda: P.idle_framed_receiver(24, gap_bits=15, address=0x11)),
    "uart_packet_bursts": ("uart+framing", lambda: P.uart_packet_bursts(24)),
    "spi_master": ("spi", lambda: P.spi_master(0, 6, 3)),
    "spi_slave": ("spi", lambda: P.spi_slave()),
    "gpio_expander": ("spi", lambda: P.gpio_expander(4, 3)),
    "i2c_write_then_read": ("i2c", lambda: P.i2c_write_then_read(10, 0x50, [0x12, 0x34], reads=2)),
    "i2c_slave": ("i2c", lambda: P.i2c_slave(0x3C)),
    "jtag_master": ("jtag", lambda: P.jtag_master(5, [(8, 0x5A, 0x3C), (4, 0x1, 0xF)])),
    "swd_host": ("swd", lambda: P.swd_host(5, [(8, 0xA5, False), (3, 0, True), (8, 0, True)])),
    "usb_ls_transmit": ("usb", lambda: P.usb_ls_transmit(33)),
    "usb_ls_transmit_coded": ("usb", lambda: P.usb_ls_transmit_coded(33)),
    "usb_ls_receive": ("usb", lambda: P.usb_ls_receive(33)),
    "usb_ls_receive_coded": ("usb", lambda: P.usb_ls_receive_coded(33)),
    "ethernet_10baset_link": ("ethernet", lambda: P.ethernet_10baset_link(72)),
    "ethernet_10baset_link_coded": ("ethernet", lambda: P.ethernet_10baset_link_coded(72)),
    "ethernet_10baset_receive": ("ethernet", lambda: P.ethernet_10baset_receive()),
    "can_transmit": ("can", lambda: P.can_transmit(20)),
    "can_transmit_coded": ("can", lambda: P.can_transmit_coded(20)),
    "can_receive": ("can", lambda: P.can_receive(40, 30)),
    "can_receive_coded": ("can", lambda: P.can_receive_coded(40, 30)),
    "hdlc_transmit": ("hdlc", lambda: P.hdlc_transmit(10)),
    "hdlc_transmit_coded": ("hdlc", lambda: P.hdlc_transmit_coded(10)),
    "hdlc_receive": ("hdlc", lambda: P.hdlc_receive()),
    "hdlc_receive_coded": ("hdlc", lambda: P.hdlc_receive_coded()),
    "onewire_master": ("onewire", lambda: P.onewire_master([("reset", 0), ("write", 0x33), ("read", 0)])),
    "ps2_receive": ("ps2", lambda: P.ps2_receive()),
    "ps2_host": ("ps2", lambda: P.ps2_host([(0xFF, 2), (0xED, 1)], 600)),
    "ws2812_transmit": ("ws2812", lambda: P.ws2812_transmit(50, 16, 32)),
    "i2s_transmit": ("i2s", lambda: P.i2s_transmit(4, 16)),
    "dmx512_transmit": ("dmx512", lambda: P.dmx512_transmit(1)),
    "quadrature_decoder": ("quadrature", lambda: P.quadrature_decoder()),
    "vga": ("vga", lambda: P.vga(4, 16, 6, 10, 8, 4, 2, 2, 3)),
    "vga_framebuffer": ("vga", lambda: P.vga_framebuffer(4, 16, 6, 10, 8, [0] * 16, 1, 2, 2, 3)),
}

CONTROL_OPS = ("wev", "fire", "pull", "push", "txp", "rd", "ldm", "j", "jz", "djnz",
               "halt", "clrev", "stream_sram_to_tx", "label")


def region(addr: int) -> tuple[str, int]:
    """8x4 config address -> (resource kind, instance)."""
    if addr < 0x10: return "timer", addr // 4
    if addr < 0x18: return "shifter", (addr - 0x10) // 4
    if addr < 0x20: return "pin", addr - 0x18
    if addr < 0x28: return "counter", (addr - 0x20) // 4
    if addr < 0x30: return "crc", 0
    if addr == 0x30: return "flags", 0
    if addr == 0x31: return "arm", 0
    if addr in (0x32, 0x33): return "shifter_burst", addr - 0x32
    if addr in (0x34, 0x35): return "contexts", 0
    if addr in (0x36, 0x37, 0x38, 0x39): return "coder", (addr - 0x36) % 2
    if 0x40 <= addr < 0x60: return "logic", (addr - 0x40) // 4
    if 0x60 <= addr < 0x80: return "byte_tile", (addr - 0x60) // 4
    if 0x80 <= addr < 0x88: return "edge", addr - 0x80
    if 0x88 <= addr < 0x90: return "crc", 1
    if 0x90 <= addr < 0xA2: return "control_actor", 0 if addr in range(0x90, 0x98) or addr == 0xA0 else 1
    return "unknown", addr


class Recorder:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.armed = False
        self.depth = 0
        self.calls: list[tuple[str, dict, bool]] = []
        self.cfg: list[tuple[int, int, bool]] = []
        self.control: list[tuple[str, tuple, bool]] = []


REC = Recorder()


def _wrap_semantic(name: str) -> None:
    orig = getattr(F.Px8, name)

    def wrapped(self, *args, **kwargs):
        if REC.depth == 0:
            import inspect
            bound = inspect.signature(orig).bind(self, *args, **kwargs)
            bound.apply_defaults()
            params = {k: v for k, v in bound.arguments.items() if k != "self"}
            REC.calls.append((name, params, REC.armed))
        REC.depth += 1
        try:
            return orig(self, *args, **kwargs)
        finally:
            REC.depth -= 1
    setattr(F.Px8, name, wrapped)


def _wrap_control(name: str) -> None:
    orig = getattr(F.Px8, name)

    def wrapped(self, *args, **kwargs):
        if REC.depth == 0:
            REC.control.append((name, args, REC.armed))
        REC.depth += 1
        try:
            return orig(self, *args, **kwargs)
        finally:
            REC.depth -= 1
    setattr(F.Px8, name, wrapped)


_orig_cfg = F.Px8.cfg


def _cfg(self, addr, value):
    REC.cfg.append((addr, value & 0xFFFF, REC.armed))
    if addr == 0x31 and value & 1:
        REC.armed = True
    return _orig_cfg(self, addr, value)


F.Px8.cfg = _cfg
for _n in ("timer", "shifter", "shifter_burst", "shifter_coder", "shifter_abort", "shifter_io",
           "shifter_data", "edge", "counter", "crc", "logic", "pin_cell", "_tile",
           "control_actor", "write_contexts", "context_select", "flags"):
    _wrap_semantic(_n)
for _n in CONTROL_OPS:
    _wrap_control(_n)


def summarize(program: str, family: str, image: list[int]) -> dict:
    used: dict[str, set] = defaultdict(set)
    for addr, _, _ in REC.cfg:
        kind, inst = region(addr)
        if kind not in ("arm", "flags", "unknown"):
            used[kind].add(inst)

    features: set[str] = set()
    timer_periods: list[int] = []
    shifter_widths: list[int] = []
    crc_widths: list[int] = []
    pins_out: dict[int, str] = {}
    pins_in: set[int] = set()
    edge_kinds: dict[int, set] = defaultdict(set)
    logic_inputs: list[int] = []
    byte_modes: set[str] = set()
    timer_inst, shifter_inst = set(), set()

    def pin_lines(line) -> None:
        if isinstance(line, int) and 32 <= line < 40:
            pins_in.add(line - 32)

    line_params = ("start", "stop", "resync", "hold", "shift", "sample", "data_in", "data",
                   "when", "absorb", "emit", "init", "end", "abort", "gate", "clear", "line",
                   "absorb_gate", "emit_gate", "event_line")
    for _, a, _ in REC.calls:
        for key in line_params:
            pin_lines(a.get(key))
        for line in a.get("inputs") or ():
            pin_lines(line)
    for name, args, _ in REC.control:
        if name == "wev" and args:
            pin_lines(args[0])

    for name, a, after in REC.calls:
        if name == "timer":
            timer_inst.add(a["k"])
            timer_periods += [a["reload"]]
            if a.get("resync") is not None: features.add("timer.resync")
            if a.get("hold") is not None: features.add("timer.hold")
            if a.get("pulse"): features.add("timer.pulse")
            if a.get("idle"): features.add("timer.idle_level")
            for key in ("start", "stop"):
                pin_lines(a.get(key) or 0)
        elif name == "shifter":
            shifter_inst.add(a["k"])
            shifter_widths.append(a["length"])
            if a["pre"] or a["post"]: features.add("shifter.frame_bits")
            if a["parity"]: features.add("shifter.parity")
            if a["lead"]: features.add("shifter.lead")
            if a["end_on_sample"]: features.add("shifter.end_on_sample")
            if a["idle"]: features.add("shifter.idle_level")
        elif name == "shifter_burst":
            features.add("shifter.burst")
        elif name == "shifter_abort":
            features.add("shifter.abort")
        elif name == "shifter_io":
            if a.get("pull") or a.get("push"): features.add("shifter.stream_io")
            if a.get("data_in") is not None:
                features.add("shifter.parallel_load_from_line")
        elif name == "shifter_coder":
            if a["stuff"]: features.add("coder.bit_stuff")
            if a["nrzi"]: features.add("coder.nrzi")
            if a["manchester"]: features.add("coder.manchester")
            if a["tail"]: features.add("coder.crc_tail")
            if a["sof"]: features.add("coder.sof_wait")
            if a["rx"]: features.add("coder.rx")
            features.add("coder")
        elif name == "edge":
            pins_in.add(a["pin"])
            kind = ("rise" if a["rise"] else "") + ("fall" if a["fall"] else "")
            edge_kinds[a["pin"]].add(kind)
            if a.get("when") is not None: features.add("edge.gated")
        elif name == "counter":
            features.add("counter")
            if a.get("mode"): features.add("counter.run_mode")
        elif name == "crc":
            crc_widths.append(a["width"])
            if a.get("link") is not None: features.add("crc.coder_link")
            if a.get("absorb_gate") is not None or a.get("emit_gate") is not None:
                features.add("crc.gates")
        elif name == "logic":
            logic_inputs.append(len(a["inputs"]))
            for line in a["inputs"]:
                pin_lines(line)
            if a.get("start"): features.add("logic.stateful")
        elif name == "pin_cell":
            mode = {0: "input", 1: "push_pull", 2: "open_drain"}[a["mode"]]
            if mode != "input":
                pins_out[a["p"]] = mode
            if a.get("src") is not None:
                pin_lines(a["src"])
        elif name == "_tile":
            byte_modes.add(["pass", "escape", "unescape", "tag", "check", "match"][a["mode"] & 7])
        elif name == "control_actor":
            features.add("control_actor")
        elif name in ("write_contexts", "context_select"):
            features.add("contexts")

    if any(m == "open_drain" for m in pins_out.values()):
        features.add("pin.open_drain")
    for pin, kinds in edge_kinds.items():
        if "risefall" in kinds or len(kinds) > 1:
            features.add("edge.both_or_multiple_per_pin")
    if byte_modes - {"pass"}:
        features.add("byte_tile")

    # Temporal profile from the PX8 control program (static, loops not unrolled).
    ops = Counter(n for n, _, _ in REC.control)
    runtime_cfg = [(a, v) for a, v, after in REC.cfg if after and a != 0x31]
    runtime_regions = sorted({region(a)[0] for a, _ in runtime_cfg})
    branches = ops["jz"] + ops["djnz"]
    temporal = {
        "event_waits": ops["wev"],
        "fires": ops["fire"],
        "data_dependent_branches": ops["jz"],
        "counted_loops": ops["djnz"],
        "fabric_reads": ops["rd"],
        "memory_reads": ops["ldm"] + ops["stream_sram_to_tx"],
        "host_fifo_ops": ops["pull"] + ops["push"] + ops["txp"],
        "runtime_config_writes": len(runtime_cfg),
        "runtime_config_words": len({a for a, _ in runtime_cfg}),
        "runtime_config_regions": runtime_regions,
        "control_program_bytes": len(image),
    }
    temporal_needs = []
    if ops["wev"] > 1 or ops["fire"] > 1:
        temporal_needs.append("event_sequencing")
    if ops["jz"] or ops["rd"]:
        temporal_needs.append("data_dependent_branch")
    if runtime_cfg:
        temporal_needs.append("runtime_reconfiguration")
    if "contexts" in features or "control_actor" in features:
        temporal_needs.append("hardware_contexts_or_actors")
    if ops["ldm"] or ops["stream_sram_to_tx"]:
        temporal_needs.append("memory_stream")

    return {
        "schema": "fit-oracle.requirement.v0",
        "program": program,
        "family": family,
        "source": SOURCE,
        "provenance": "extracted: resources the 8x4 program allocates (an upper bound, not a minimum)",
        "resources": {
            "timer": len(timer_inst | used.get("timer", set())),
            "shifter": len(shifter_inst | used.get("shifter", set())),
            "coder": len(used.get("coder", ())),
            "counter": len(used.get("counter", ())),
            "crc": len(used.get("crc", ())),
            "logic_cell": len(used.get("logic", ())),
            "edge_cell": len(used.get("edge", ())),
            "byte_tile": len(used.get("byte_tile", ())),
            "control_actor": len(used.get("control_actor", ())),
            "input_pins": len(pins_in - set(pins_out)),
            "output_pins": len(pins_out),
            "bidirectional_pins": len(pins_in & set(pins_out)),
        },
        "parameters": {
            "timer_reload_max": max(timer_periods, default=0),
            "timer_reload_min": min([t for t in timer_periods if t], default=0),
            "shifter_width_max": max(shifter_widths, default=0),
            "crc_width_max": max(crc_widths, default=0),
            "logic_inputs_max": max(logic_inputs, default=0),
            "logic_inputs_total": sum(logic_inputs),
            "logic_cell_inputs": sorted(logic_inputs, reverse=True),
            "byte_tile_modes": sorted(byte_modes),
        },
        "features": sorted(features),
        "temporal": temporal,
        "temporal_needs": temporal_needs,
    }


def main() -> None:
    out = HERE / "requirements"
    out.mkdir(exist_ok=True)
    for program, (family, build) in PROGRAMS.items():
        REC.reset()
        image = build()
        req = summarize(program, family, image)
        (out / f"{program}.json").write_text(json.dumps(req, indent=1) + "\n")
        r = req["resources"]
        print(f"{program:28s} T{r['timer']} S{r['shifter']} C{r['coder']} K{r['counter']} "
              f"CRC{r['crc']} L{r['logic_cell']} E{r['edge_cell']} B{r['byte_tile']} "
              f"in{r['input_pins']} out{r['output_pins']} bi{r['bidirectional_pins']} "
              f"| {','.join(req['temporal_needs'])}")


if __name__ == "__main__":
    main()

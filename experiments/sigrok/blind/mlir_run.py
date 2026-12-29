"""Compare MLIR semantics to host-visible GRID12 transactions and GPIO timing."""

import argparse
import json
import os
import random
import subprocess
import sys
from hashlib import sha256
import tempfile
from itertools import pairwise
from pathlib import Path

import sim
from framed_run import intervals
from grade import check_decoder, decode
from parity_run import pulse_bits

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from architecture.verification.images import write

COMPILER = Path(os.environ.get("GRID12_COMPILER", ROOT.parent / "protocol-emulator-compiler"))
EXAMPLES = COMPILER / "backend/grid12/examples"
VECTORS = json.loads(Path(__file__).with_name("mlir_vectors.json").read_text())
HZ = 50_000_000
NS = 1_000_000_000 // HZ


TOOL = os.getenv("PROTOCOL_OPT", COMPILER / "build/protocol-opt")


def simulate(source, requests):
    reply = subprocess.check_output([TOOL, source, "--run", "-"], text=True, input=json.dumps(requests))
    return json.loads(reply)


def deploy(source, hz, pins, capacity=1024, extra=()):
    graph = subprocess.check_output(
        [TOOL, source, "--grid12", str(hz), "--emit", source.stem, json.dumps(pins), str(capacity), *extra]
    )
    digest = sha256(json.dumps(json.loads(graph), sort_keys=True).encode()).hexdigest()
    if digest not in VECTORS:
        raise ValueError(f"{source.stem}: no verified image for emitted graph {digest}")
    vector = VECTORS[digest]
    write(sim.ROOT / "images", source.stem, bytes.fromhex(vector["hex"]), vector["interface"])


def compare(expected, actual):
    for i in range(max(len(expected), len(actual))):
        if expected[i : i + 1] != actual[i : i + 1]:
            raise AssertionError(
                f"RTL trace differs at event {i}: IR {expected[i : i + 1]}, GPIO {actual[i : i + 1]}"
            )


def start(name, length, payload=None):
    host = sim.Host(name)
    port = host.meta["streams"]["received"]["port"]
    base = host.meta["dma_buffers"][port]["base"]
    descriptor = base.to_bytes(2, "little") + length.to_bytes(2, "little") + bytes([0])
    for i, b in enumerate(descriptor):
        host.write(8192 + {"writer": 8, "writer2": 72}[port] + i, b)
    host.start(*([payload] if payload else []), record=False)
    host.wait(60)
    return host


def read(host, count):
    host.wait(40)
    port = host.meta["streams"]["received"]["port"]
    base = host.meta["dma_buffers"][port]["base"]
    for i in range(count):
        host.select(base + i)
        host.command(3, 0)
        host.wait(8)
        host.commands.append("1 1 0 225 3\n")
    return [value for duration, value in host.capture(0) for _ in range(duration)]


def reactive(count):
    """Exercise arbitrary next-state equations without exposing DUT hierarchy."""
    rng = random.Random(343)
    for name, ports in (
        ("nrzi", ["clock", "line", "decoded"]),
        ("ami", ["clock", "positive", "negative", "bit"]),
        ("crc3", ["clock", "line", "valid"]),
        ("alternate", ["clock", "line", "delayed"]),
    ):
        source = EXAMPLES / (name + ".mlir")
        peer, expected, intervals = [], [], []
        previous = residue = cycle = 0
        history = 9
        for _ in range(count):
            symbol = rng.randrange(4 if name == "ami" else 2)
            if name == "nrzi":
                bit = int(previous == symbol)
                previous = symbol
            elif name == "alternate":
                bit = history >> 3
                history = ((history << 1) & 15) | (symbol ^ (len(expected) & 1))
            elif name == "ami":
                bit = int(symbol == 1 + previous)
                previous ^= bit
            else:
                residue = (residue << 1) | symbol
                if residue & 8:
                    residue ^= 11
                bit = int(residue == 0)
            values = {p: (symbol >> j) & 1 for j, p in enumerate(ports[1:-1])}
            for clock in (0, 1):
                values["clock"] = clock
                peer.append((cycle * NS, values.copy()))
                if clock:
                    expected.append((cycle, bit))
                duration = rng.randrange(5, 18)
                intervals.append(
                    (
                        duration,
                        224
                        - (32 if not symbol & 1 else 0)
                        - (64 if name == "ami" and not symbol & 2 else 0)
                        + clock,
                    )
                )
                cycle += duration
        initial = dict.fromkeys(ports[:-1], 1)
        result = simulate(
            source, {"initial": initial, "peer": peer, "buffers": {}, "until_ns": cycle * NS}
        )
        compare(expected, [(e["ns"] // NS, e["value"]) for e in result["trace"]])
        deploy(source, HZ, {p: i for i, p in enumerate(ports)})
        host = sim.Host(name)
        host.start(record=False)
        host.wait(20)
        for duration, io in intervals:
            host.commands.append(f"{duration} 1 0 {io} 1\n")
        runs = host.capture(0)
        observed = [pins for duration, pins in runs for _ in range(duration)]
        changes = {t + 3: v for t, v in expected}
        value = 0
        assert len(observed) == cycle
        for t, pins in enumerate(observed):
            value = changes.get(t, value)
            assert pins >> 4 == 1 << (len(ports) + 3)
            assert pins >> (len(ports) - 1) & 1 == value, (name, t, pins, value, expected[:8])
        print("PASS", name, count, "symbols through generated LUTs")


def periodic(count):
    source = EXAMPLES / "receiver.mlir"
    rng = random.Random(2357)
    body = bytes([0xFE, 0x5A]) + bytes(range(count))
    count = len(body)
    stimuli = []
    t = 0
    for index, byte in enumerate(body):
        stimuli.append((t, 0))
        for i in range(8):
            # Include changes exactly on the specified sampling boundary.
            t0 = t + 50 * (i + 1)
            # A fall on sample eight must not trigger a second capture.
            lead = 0 if index == 0 and i == 7 else rng.randrange(0, 49)
            stimuli.append((t0 - lead, byte >> (7 - i) & 1))
        stimuli.append((t + 401, 1))
        t += 910 if index == 0 else rng.randint(412, 550)
    peer = [(cycle * NS, {"data": value}) for cycle, value in stimuli]
    result = simulate(source, {"initial": {"data": 1}, "peer": peer, "buffers": {}, "until_ns": t * NS})
    expected = [e["value"] for e in result["trace"] if e["kind"] == "write"]
    compare(list(body), expected)
    deploy(source, HZ, {"data": 0}, count)
    host = start(source.stem, count)
    for (cycle, value), (stop, _) in zip(stimuli, stimuli[1:] + [(t, 1)]):
        host.commands.append(f"{stop - cycle} 1 0 {224 + value} 0\n")
    actual = read(host, count)
    compare(expected, actual)
    print("PASS periodic receiver", count, "samples via SRAM")


def edge_crc(bank, profile, width, poly):
    """Capture one rising-edge byte on the selected DMA port without a shifter."""
    source = EXAMPLES / "edge_rx.mlir"
    deploy(source, HZ, {"sck": 0, "miso": 1, "crc_data": 2, "crc_pending": 3},
           1, ("--bank", bank, "--crc", "writer", profile))
    for byte in (0x00, 0x01, 0xa5, 0xff):
        host = start(source.stem, 1)
        assert host.meta["fabric"]["direct_ports"] == ["writer" if bank == "west" else "writer2"]
        assert set(host.meta["placement"]) == {"crc.result"}
        for bit in reversed(range(8)):
            io = 192 | ((byte >> bit) & 1) << 5
            host.commands.extend([f"6 1 0 {io} 0\n", f"6 1 0 {io+1} 0\n"])
        host.commands.append("65 1 0 225 1\n")
        values = read(host, 1)
        assert values[-1] == byte, (byte, values[-1])
        valid = [v for v in values[:-1] if v & 8]
        assert len(valid) >= 32 and all(v >> 4 == 0xc0 for v in valid)
        result = sum(((v >> 2) & 1) << (31-i) for i,v in enumerate(valid[:32]))
        # Independent MSB-first polynomial division.
        expected = byte << width
        for bit in reversed(range(8)):
            if expected & (1 << (width+bit)):
                expected ^= ((1 << width) | poly) << bit
        assert result == expected, (byte, result, expected)
    print("PASS MLIR edge RX, direct SRAM readback and GPIO results", bank, profile)


def edge_tx(bank):
    source = EXAMPLES / "edge_tx.mlir"
    deploy(source, HZ, {"sck": 0, "mosi": 1, "crc_data": 2, "crc_pending": 3},
           1, ("--bank", bank, "--crc", "reader", "crc16"))
    for byte in (0x80, 0x5a, 0x01):
        host = sim.Host(source.stem)
        assert host.meta["fabric"]["direct_ports"] == ["reader" if bank == "west" else "reader2"]
        host.start(bytes([byte]), record=False)
        host.wait(60)
        for _ in range(8):
            host.commands.extend(["6 1 0 224 1\n", "6 1 0 225 1\n"])
        host.commands.append("60 1 0 225 1\n")
        pins = [v for n,v in host.capture(0) for _ in range(n)]
        assert all(v >> 4 == 0xe0 for v in pins)
        payload = sum(((pins[12*i+5] >> 1) & 1) << (7-i) for i in range(8))
        assert payload == byte, (payload, byte)
        valid = [v for v in pins if v & 8]
        assert len(valid) >= 32
        result = sum(((v >> 2) & 1) << (31-i) for i,v in enumerate(valid[:32]))
        expected = byte << 16
        for bit in reversed(range(8)):
            if expected & (1 << (16+bit)):
                expected ^= 0x11021 << bit
        assert result == expected, (byte, result, expected)
    print("PASS MLIR direct SRAM TX and CRC16 GPIO results", bank)


def duplex(count):
    source = EXAMPLES / "duplex.mlir"
    rng = random.Random(897)
    cases = []
    for value in range(count):
        payload = bytes([value])
        reply = rng.randrange(256)
        t = 0
        peer = []
        for i in reversed(range(8)):
            for level in (0, 1):
                peer.append((t * NS, {"sck": level, "miso": reply >> i & 1}))
                t += rng.randint(6, 20)
        cases.append((payload, reply, peer, t))
    results = simulate(
        source,
        [
            {
                "initial": {"sck": 1, "miso": 1},
                "peer": peer,
                "buffers": {"out": payload.hex()},
                "until_ns": t * NS,
            }
            for payload, _, peer, t in cases
        ],
    )
    trials = []
    for (payload, reply, peer, t), result in zip(cases, results, strict=True):
        assert not result["blocked"]
        drive = [(e["ns"] // NS + 3, e["value"]) for e in result["trace"] if e["kind"] == "drive"]
        written = [e["value"] for e in result["trace"] if e["kind"] == "write"]
        assert written == [reply]
        (done,) = [
            e["ns"] // NS + 5
            for e in result["trace"]
            if e["kind"] == "done" and e["process"] == "transaction"
        ]
        trials.append((payload, peer, t, drive, written, done))
    deploy(source, HZ, {"sck": 0, "miso": 1, "mosi": 2, "done": 3})
    for payload, peer, end, drive, written, done in trials:
        host = start(source.stem, 1, payload)
        for (ns, pins), (stop, _) in zip(peer, peer[1:] + [(end * NS, {})]):
            io = 192 | pins["sck"] | pins["miso"] << 5
            host.commands.append(f"{(stop - ns) // NS} 1 0 {io} 1\n")
        host.commands.append("12 1 0 224 1\n")
        captured = read(host, 1)
        compare(written, captured[-1:])
        edges = dict(drive)
        value = 0
        assert len(captured) == end + 13
        for t, pins in enumerate(captured[:-1]):
            value = edges.get(t, value)
            assert pins >> 4 == 0xC0 and (pins >> 2) & 3 == value + 2 * (t >= done), (
                payload,
                t,
                pins,
                value,
                done,
            )
    print("PASS duplex", count, "transfers, MOSI, joined completion and MISO SRAM readback")


def qi(values, sigrok, source):
    cases = []
    bodies = [bytes([1, value]) for value in values]
    results = simulate(
        source,
        [
            {"initial": {}, "peer": [], "buffers": {"body": b.hex()}, "until_ns": 100_000_000}
            for b in bodies
        ],
    )
    for body, result in zip(bodies, results, strict=True):
        expected = [(e["ns"], e["value"]) for e in result["trace"] if e["kind"] == "drive"]
        assert not result["blocked"]
        packet, widths = intervals(body, qi=True, crc=False)
        durations = [b[0] - a[0] for a, b in pairwise(expected)]
        if durations != [w * 250000 for w in widths]:
            raise AssertionError(f"IR disagrees with framing oracle for {body.hex()}")
        cases.append((body, expected, packet))
    deploy(source, 1_000_000, {"line": 0})
    for body, expected, packet in cases:
        host = sim.Host(source.stem)
        host.start(body)
        runs = host.capture(expected[-1][0] // 1000 + 8000)
        assert runs[0][1] == 30 and runs[-1][0] >= 5000
        # A host/DMA launch precedes the first symbol. Compare all subsequent times exactly.
        actual = []
        t = 0
        for duration, pins in runs[1:]:
            assert pins >> 4 == 1 and pins & 14 == 14
            actual.append((t, pins & 1))
            t += duration * 1000
        compare(expected, actual)
        if sigrok:
            check_decoder("qi", decode("qi", host.rate, runs), packet)
    print("PASS Qi", len(cases), "IR/GPIO traces", "and sigrok" if sigrok else "")


def raw_senders(count, sigrok):
    """The host supplies raw bytes. Compare native graph, resolved pads and decoder."""
    from integrity_run import dual, sensor

    for name, fn, rate, pins, capacity, buffer in (
        ("dual", dual, HZ, {"a": 0, "b": 1}, 1024, "packet"),
        ("sensor", sensor, 1_000_000, {"sda": 0}, 4, "reading"),
    ):
        source = EXAMPLES / (name + ".mlir")
        deploy(source, rate, pins, capacity)
        if fn == sensor:
            # Resolve the exact qualification threshold at the pin.
            for width in (749, 750):
                host = sim.Host(name)
                host.start(bytes(4))
                host.wait(35)
                host.commands.append(f"{width} 1 0 224 1\n")
                assert any(p & 16 for _, p in host.capture(300)) == (width == 750)
        requests, observations = [], []
        for i in range(count):
            host, _, capture, decoder, expected = fn(i, random.Random(f"graph/{name}/{i}"))
            if sigrok:
                check_decoder(decoder, decode(decoder, host.rate, capture), expected)
            req = {"buffers": {buffer: expected[:-1].hex()}, "until_ns": 10000000,
                   "initial": {}, "peer": []}
            if fn == sensor:
                # Include a rejected short request before each valid request.
                req["initial"] = {"sda": 1}
                req["peer"] = [[1000, {"sda": 0}], [501000, {"sda": 1}],
                               [901000, {"sda": 0}], [1901000, {"sda": 1}]]
                # Compare each open-drain edge from release of the request.
                t = 0
                edges = []
                for duration, value in capture[2:]:
                    if t:
                        edges.append((t, value & 1))
                    t += duration * 1000
                observations.append(edges)
            else:
                # The final idle level merges into the trailing high interval.
                observations.append([v & 3 for n, v in capture[1:-1]
                                     for _ in range(n // 12)] + [3])
            requests.append(req)
        for result, obs in zip(simulate(source, requests), observations, strict=True):
            assert not result["blocked"]
            trace = [e for e in result["trace"] if e["kind"] == "drive"]
            if fn == sensor:
                # Synchronizer and row launch add up to six clocks in total.
                assert len(trace) == len(obs) == 84
                for event, (t, v) in zip(trace, obs, strict=True):
                    assert event["value"] == v and 0 <= t - (event["ns"] - 1901000) <= 6000
            else:
                assert len(trace) == len(obs) * 2
                for i, v in enumerate(obs):
                    a, b = trace[2*i:2*i+2]
                    assert a["ns"] == b["ns"] == 240*i
                    assert (a["name"], b["name"]) == ("a", "b")
                    assert a["value"] | (b["value"] << 1) == v
        print("PASS", decoder, count, "raw payload IR/GPIO traces", "and sigrok" if sigrok else "")


def wiegand(source):
    cases = []
    rng = random.Random(233)
    for fault in range(30):
        bits = pulse_bits(rng, fault)
        peer = []
        t = 30
        for bit in bits:
            peer.append((t * 1000, {"zero": int(bit == 1), "one": int(bit == 0)}))
            t += rng.randint(20, 80)
            peer.append((t * 1000, {"zero": 1, "one": 1}))
            t += rng.randint(200, 1200)
        cases.append((peer, t))
    results = simulate(
        source,
        [
            {"initial": {"zero": 1, "one": 1}, "peer": peer, "buffers": {}, "until_ns": t * 1000}
            for peer, t in cases
        ],
    )
    trials = []
    for fault, ((peer, t), result) in enumerate(zip(cases, results, strict=True)):
        verdict = [(e["ns"], 4 + 8 * e["value"]) for e in result["trace"] if e["kind"] == "valid"]
        assert bool(result["blocked"]) == (fault == 26)
        assert [v for _, v in verdict] == ([] if fault == 26 else [12 if fault >= 28 else 4])
        trials.append((peer, t, verdict))
    deploy(source, 1_000_000, {"zero": 0, "one": 1, "done": 2, "valid": 3})
    for peer, end, expected in trials:
        host = sim.Host(source.stem)
        host.start()
        host.wait(30)
        for (ns, pins), (stop, _) in zip(peer, peer[1:] + [(end * 1000, {})]):
            io = 192 | pins["zero"] | pins["one"] << 5
            host.commands.append(f"{(stop - ns) // 1000} 1 0 {io} 1\n")
        actual = []
        t = last = 0
        for duration, pins in host.capture(2000):
            assert pins >> 4 == 0xC0
            if pins & 12 != last:
                last = pins & 12
                actual.append(((t - 5) * 1000, last))
            t += duration
        compare(expected, actual)
    print("PASS Wiegand", len(cases), "IR/GPIO traces")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--sigrok", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        sim.ROOT = Path(tmp)
        n = 12 if args.quick else 256
        raw_senders(n, args.sigrok)
        reactive(n * 4)
        periodic(n)
        edge_crc("west", "crc8", 8, 0x07)
        edge_crc("east", "crc32c", 32, 0x1edc6f41)
        edge_tx("west")
        edge_tx("east")
        duplex(n)
        wiegand(EXAMPLES / "wiegand.mlir")
        qi([0, 1, 127, 255] if args.quick else range(256), args.sigrok, EXAMPLES / "qi.mlir")

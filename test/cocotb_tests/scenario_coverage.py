"""Pin-level scenarios. Credit a case only after all comparisons and peer checks."""
from collections import Counter
import json
from pathlib import Path
import sys


def scenarios(test, interface, delay):
    for step in test["steps"]:
        target = step.get("target", {})
        op = step["op"]
        if op == "read_packet":
            yield "packet.error" if step["expect"]["error"] else "packet.clean"
        elif op == "call":
            yield "call.delayed" if delay else "call.immediate"
        elif "stream" in target:
            port = interface["streams"][target["stream"]]["port"]
            yield f"{port}.{op}"
        elif "peer" in target:
            yield f"peer.{op}"


def record(path, stem, test, interface, delay):
    case = {"program": Path(stem).name.split(".")[0], "test": test["name"],
            "delay": delay, "hits": list(scenarios(test, interface, delay))}
    with Path(path).open("a") as out:
        print(json.dumps(case), file=out)


COMMON = {"call.immediate", "call.delayed", "packet.clean", "packet.error",
          "peer.read", "peer.write", "reader.write", "reader.write_packet",
          "writer.read", "writer2.read"}
REQUIRED = {
    "compiled_sw": COMMON | {"page.read", "held.write", "reader2.write", "reader2.write_packet"},
    "compiled_nibble_sw": COMMON | {"reader2.write", "reader2.write_packet"},
    "regressions": COMMON | {"host.read", "peer.entdaa"},
}


def check(suite, report):
    counts = Counter()
    programs = set()
    for line in report.read_text().splitlines():
        case = json.loads(line)
        programs.add(case["program"])
        counts.update(case["hits"])
    required = REQUIRED[suite]
    print(f"### {suite} — {len(programs)} programs\n")
    print("| Checked scenario | Hits |\n|---|---:|")
    for name in sorted(required | counts.keys()):
        print(f"| {name} | {counts[name]} |")
    missing = required - counts.keys()
    if missing:
        raise SystemExit(f"Uncovered scenarios in {suite} — {sorted(missing)}")


if __name__ == "__main__":
    check(sys.argv[1], Path(sys.argv[2]))

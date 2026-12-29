"""Required pin-observable outcomes. Count only checked transactions."""
from itertools import product
import json
import logging
import os
import sys
from pathlib import Path


SITES = (1, 3, 4, 6, 7, 8, 9, 11)
PLAN = {
    "host_branches": (SITES, range(2), range(2), range(2)),
    "retired_tags": (SITES, range(4)),
    "sram_slots": (SITES, ("aligned", "compact"), ("first", "last")),
    "payload_during_playback": (range(2), ("read", "write")),
    "range_recovery": (range(2), ("past_end", "reversed", "odd_loop", "loop_outside", "wrong_bank")),
}


class Coverage:
    def __init__(self, name):
        self.name = name
        self.hits = dict.fromkeys(product(*PLAN[name]), 0)

    def hit(self, *key):
        assert key in self.hits, (self.name, key)
        self.hits[key] += 1

    def check(self):
        missing = [key for key, count in self.hits.items() if not count]
        total = len(self.hits)
        logging.getLogger("cocotb.refill").info("Coverage %s %d/%d", self.name, total-len(missing), total)
        if directory := os.getenv("REFILL_COVERAGE_DIR"):
            path = Path(directory)
            path.mkdir(parents=True, exist_ok=True)
            bins = [{"bin": key, "hits": hits} for key, hits in self.hits.items()]
            (path / f"{self.name}.json").write_text(json.dumps(bins, indent=2) + "\n")
        assert total and not missing, (self.name, "missing bins", missing)


def check(directory):
    print("| Refill coverage | Hit | Required |")
    print("|---|---:|---:|")
    passed = True
    for group, axes in PLAN.items():
        expected = set(product(*axes))
        path = directory / f"{group}.json"
        rows = json.loads(path.read_text()) if path.is_file() else []
        hits = {tuple(row["bin"]) for row in rows if row["hits"] > 0}
        print(f"| {group} | {len(hits & expected)} | {len(expected)} |")
        if hits != expected:
            print(f"{group} missing {sorted(expected-hits)}, unexpected {sorted(hits-expected)}",
                  file=sys.stderr)
            passed = False
    return passed


if __name__ == "__main__":
    sys.exit(not check(Path(sys.argv[1])))

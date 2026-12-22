#!/usr/bin/env python3
"""Exhaustive edge check and delay table of the switch-grid routing graph.

The graph's edge rounds (tools/sta/edges_grid15.json, written by the compiler's
fabric_graph/exhaustive.py, the graph's single source) become one Tcl for
tools/sta/run.sh: per round, the round's selector fields are fixed by
set_case_analysis on their configuration latches, and for every edge of
the round OpenSTA looks for the path through the source node's kept cell
to the destination's (src/fabric_tap.v, src/switch_track_buf.v; every
anchor output is made a path endpoint). An edge whose path is missing is
not in the layout as the graph says. The delay between the two cells is
the edge's delay at that corner.

    tools/sta/edges.py tcl NETLIST CASES.json OUT.tcl
    tools/sta/edges.py report OUT_DIR CASES.json DELAYS.json  (after run.sh)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config_case import find_latches, tcl_name  # noqa: E402

PROC = r"""
proc edge_check {a b key} {
  set ps [find_timing_paths -through [get_pins "$a/X"] -to [get_pins "$b/X"] -path_delay max -group_path_count 1]
  if {![llength $ps]} { puts "$key MISSING"; return }
  set p [lindex $ps 0]
  set ta {}; set tb {}
  foreach pt [get_property $p points] {
    set n [get_full_name [get_property $pt pin]]
    if {$n eq "[sta::unescape $a]/X" || $n eq "$a/X"} { set ta [get_property $pt arrival] }
    if {$n eq "[sta::unescape $b]/X" || $n eq "$b/X"} { set tb [get_property $pt arrival] }
  }
  if {$ta eq {} || $tb eq {}} { puts "$key NOPOINT"; return }
  puts "$key [format %.4f [expr {$tb - $ta}]]"
}
"""


def tcl(netlist: str, cases: str, out: str) -> None:
    data = json.loads(Path(cases).read_text())
    latch_of = {bit: name for name, bit in find_latches(Path(netlist).read_text()).items()}
    anchors = sorted({a for r in data['rounds'] for e in r['edges'] for a in e[:2]})
    lines = ["# edges.py: exhaustive routing-graph edge check (" + data['source'] + ")",
             "if {![info exists ::env(STA_SWITCH_CHAINS)] || $::env(STA_SWITCH_CHAINS) ne \"full\"} {",
             "  error \"edges.py needs STA_SWITCH_CHAINS=full (the track cells' arcs)\"", "}",
             PROC.replace("sta::unescape $a", "string map {\\\\ {}} $a").replace("sta::unescape $b", "string map {\\\\ {}} $b")]
    for a in anchors:
        lines.append(f"if {{![llength [get_cells -quiet {{{tcl_name(a)}}}]]}} {{ puts \"ANCHOR_MISSING {a}\" }}")
    # An internal path endpoint (set_max_delay -to) ends the paths through
    # it, so only the destinations of one batch are endpoints at a time,
    # and a batch holds edges whose destinations are all at one graph depth:
    # no source, and nothing upstream of it, is an endpoint then.
    preds = {}
    for r in data['rounds']:
        for _, _, key in r['edges']:
            src, dst = key.split('|')
            preds.setdefault(dst, set()).add(src)
    depth = {}

    def d(n):
        if n not in depth:
            depth[n] = 0
            depth[n] = 1 + max((d(m) for m in preds.get(n, ())), default=-1)
        return depth[n]
    lines.append("sta::redirect_file_begin $::env(OUT)/edges.txt")
    unlatched = set()
    for i, r in enumerate(data['rounds']):
        lines.append(f"puts \"# round {i}\"")
        for lo, width, code in r['fields']:
            for k in range(width):
                name = latch_of.get(lo + k)
                if name is None:
                    unlatched.add(lo + k)
                    continue
                lines.append(f"set_case_analysis {code >> k & 1} [get_pins {{{tcl_name(name)}/Q}}]")
        batches = {}
        for a, b, key in r['edges']:
            batches.setdefault(d(key.split('|')[1]), []).append((a, b, key))
        for lvl in sorted(batches):
            dsts = sorted({b for _, b, _ in batches[lvl]})
            lines.append("set ends {}")
            for b in dsts:
                lines.append(f"lappend ends {{*}}[get_pins {{{tcl_name(b)}/X}}]")
            lines.append("set_max_delay 1000 -to $ends")
            for a, b, key in batches[lvl]:
                lines.append(f"edge_check {{{tcl_name(a)}}} {{{tcl_name(b)}}} {{{key}}}")
            lines.append("unset_path_exceptions -to $ends")
    lines.append("sta::redirect_file_end")
    Path(out).write_text("\n".join(lines) + "\n")
    n = sum(len(r['edges']) for r in data['rounds'])
    print(f"{len(data['rounds'])} rounds, {n} edges, {len(anchors)} anchors; "
          f"{len(unlatched)} selector bits with no latch in the netlist")
    if unlatched:
        sys.exit(f"selector bits without a latch: {sorted(unlatched)[:10]}")


def report(out_dir: str, cases: str, delays: str) -> None:
    data = json.loads(Path(cases).read_text())
    want = {e[2] for r in data['rounds'] for e in r['edges']}
    table, bad, status = {}, [], 0
    for c in ("nom_slow_1p08V_125C", "nom_typ_1p20V_25C", "nom_fast_1p32V_m40C"):
        f = Path(out_dir) / c / "edges.txt"
        got = {}
        if f.exists():
            for line in f.read_text().splitlines():
                if line.startswith(('#', 'Warning')) or not line.strip():
                    continue
                k, v = line.rsplit(' ', 1)
                got[k] = v
        miss = sorted(k for k in want if k not in got or not got[k][0] in '-0123456789')
        bad += [(c, k, got.get(k, 'NOT RUN')) for k in miss]
        table[c] = {k: float(v) for k, v in got.items() if k in want and v[0] in '-0123456789'}
        print(f"{c}: {len(table[c])}/{len(want)} edges found"
              + (f", worst {max(table[c].values()):.3f} ns" if table[c] else ""))
    Path(delays).write_text(json.dumps(table, indent=0, sort_keys=True))
    for c, k, v in bad[:20]:
        print(f"  {c}: {k} {v}")
    if bad:
        status = 1
        print(f"{len(bad)} edge checks failed")
    for line in (Path(out_dir) / "nom_slow_1p08V_125C" / "sta.log").read_text().splitlines() \
            if (Path(out_dir) / "nom_slow_1p08V_125C" / "sta.log").exists() else []:
        if 'ANCHOR_MISSING' in line:
            print(" ", line)
            status = 1
    sys.exit(status)


if __name__ == '__main__':
    {'tcl': tcl, 'report': report}[sys.argv[1]](*sys.argv[2:5])

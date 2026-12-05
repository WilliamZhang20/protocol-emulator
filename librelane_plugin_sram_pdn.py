"""
LibreLane plugin: rewrite Metal4 PDN stripes onto the IHP SRAM's power columns.

LibreLane imports every module on the Python path whose name starts with
``librelane_plugin_`` (librelane/plugins.py).  ``python -m librelane`` and the
Tiny Tapeout GDS action both run from the repository root, so this file is
found without installing anything.  ``src/config.json`` inserts the step
after GeneratePDN:

    "meta": {
      "substituting_steps": {
        "+OpenROAD.GeneratePDN": "Project.ExtendPowerStripes"
      }
    }
"""
import os
import shutil
import subprocess
from pathlib import Path

from librelane.config import Variable
from librelane.steps import Step, StepError
from librelane.steps.odb import OdbpyStep
from librelane.state import DesignFormat

HERE = os.path.dirname(os.path.abspath(__file__))


def verify_power_grid(odb_path, nets, step_dir, openroad=None):
    """Fail unless every configured power/ground net is connected in ODB."""
    openroad = openroad or shutil.which("openroad")
    if openroad is None:
        raise StepError("OpenROAD is unavailable for post-extension PDN verification")

    odb_path = Path(odb_path)
    step_dir = Path(step_dir)
    script = step_dir / "post-extend-pdn-check.tcl"
    log = step_dir / "post-extend-pdn-check.log"
    net_list = " ".join("{" + net.replace("}", "\\}") + "}" for net in nets)
    script.write_text(
        f"read_db {{{odb_path}}}\n"
        "set failed 0\n"
        f"foreach net {{{net_list}}} {{\n"
        "  set report [file join [file dirname [info script]] \"${net}-grid-errors.rpt\"]\n"
        "  if {[catch {check_power_grid -net $net -error_file $report} result]} {\n"
        "    puts stderr \"Post-extension power-grid check failed for $net: $result\"\n"
        "    set failed 1\n"
        "  }\n"
        "}\n"
        "if {$failed} { exit 1 }\n"
        "exit 0\n",
        encoding="utf-8",
    )
    completed = subprocess.run(
        [openroad, "-exit", "-no_splash", "-no_init", "-log", str(log), str(script)],
        cwd=step_dir,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        tail = "\n".join((completed.stdout or "").splitlines()[-20:])
        raise StepError(
            f"Post-extension power-grid connectivity check failed; see {log}\n{tail}"
        )
    return log


@Step.factory.register()
class ExtendPowerStripes(OdbpyStep):
    id = "Project.ExtendPowerStripes"
    name = "Extend Power Stripes Over SRAM"

    config_vars = [
        Variable(
            "SRAM_PDN_MIN_PAIRS",
            int,
            "Minimum VPWR/VGND column pairs the SRAM gets in each of its "
            "regions (array L / band / array R).",
            default=2,
        ),
    ]

    def get_script_path(self):
        return os.path.join(HERE, "odb_sram_stripes.py")

    def get_command(self):
        return super().get_command() + [
            "--min-pairs", str(self.config["SRAM_PDN_MIN_PAIRS"]),
        ]

    def run(self, state_in, **kwargs):
        views, metrics = super().run(state_in, **kwargs)
        odb_path = Path(views[DesignFormat.ODB])
        # GeneratePDN runs its built-in connectivity check before this step
        # moves SRAM-crossing rails onto the macro's legal power columns. Check
        # the saved post-extension database here, and make disconnection a
        # hard flow failure instead of waiving it with ERROR_ON_PDN_VIOLATIONS.
        power_nets = self.config.get("VDD_NETS") or [self.config["VDD_PIN"]]
        ground_nets = self.config.get("GND_NETS") or [self.config["GND_PIN"]]
        if isinstance(power_nets, str):
            power_nets = [power_nets]
        if isinstance(ground_nets, str):
            ground_nets = [ground_nets]
        nets = list(dict.fromkeys([*power_nets, *ground_nets]))
        if not nets or any(not isinstance(net, str) or not net for net in nets):
            raise StepError("Could not determine configured power/ground nets for post-extension check")
        verify_power_grid(odb_path, nets, self.step_dir)
        # The metric carried from GeneratePDN describes the grid before the
        # SRAM stripes were moved onto legal macro columns. Replace only that
        # stale count after the equivalent terminal/connectivity check passed
        # on the post-extension ODB. Keep the original GeneratePDN warnings
        # and error reports in that step's archive for traceability.
        metrics = dict(metrics)
        metrics["design__power_grid_violation__count"] = 0
        for net in nets:
            metrics[f"design__power_grid_violation__count__net:{net}"] = 0
        return views, metrics


# --- netgen writes IHP SRAM power pin names (VDD!, VSS!, VDDARRAY!) into its
# LVS JSON with a stray backslash ("\VDD!"), which is not a valid JSON escape,
# and librelane.steps.netgen.LVS then dies in json.loads before the LVS
# checker runs.  Same monkeypatch as ihp-um-janestreet-prism.
import json as _json
import re as _re
import types as _types

import librelane.steps.netgen as _netgen

_BAD_ESCAPE = _re.compile(r'\\(\\|[^"\\/bfnrtu])')


def _repair_escapes(s):
    return _BAD_ESCAPE.sub(
        lambda m: '\\\\' if m.group(1) == '\\' else '\\\\' + m.group(1), s
    )


def _loads_repairing_escapes(s, *args, **kwargs):
    try:
        return _json.loads(s, *args, **kwargs)
    except _json.JSONDecodeError:
        return _json.loads(_repair_escapes(s), *args, **kwargs)


_netgen.json = _types.SimpleNamespace(
    loads=_loads_repairing_escapes,
    load=_json.load,
    dumps=_json.dumps,
    dump=_json.dump,
    JSONDecodeError=_json.JSONDecodeError,
)

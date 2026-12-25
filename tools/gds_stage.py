"""Split the pinned Tiny Tapeout action immediately before detailed routing."""
from pathlib import Path
import os
import sys


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Unexpected Tiny Tapeout source near {old!r}")
    return text.replace(old, new)


def prepare_action(text, stage):
    # Preview already runs separately. Publish signoff artifacts only after routing.
    end = "Show build files (for debugging)" if stage == "place" else "Render PNG from GDS"
    text = replace_once(text, "    - name: " + end + "\n", "\0").split("\0")[0]
    return replace_once(text, "      run: ./tt/tt_tool.py --harden $TT_ARGS",
                        f"""      run: |
        python3 tools/gds_stage.py tools {stage}
        ./tt/tt_tool.py --harden $TT_ARGS""")


def prepare_tools(text, stage, threads):
    if stage == "place":
        options = "--to OpenROAD.STAMidPNR-3"
    else:
        # Preserve all earlier reports for GDS_logs and use an explicit state
        # because artifact extraction can change modification times.
        text = replace_once(text, '        shutil.rmtree("runs/wokwi", ignore_errors=True)\n', '')
        states = list(Path("runs/wokwi").glob("*-openroad-stamidpnr-3/state_out.json"))
        if len(states) != 1:
            raise ValueError(f"Expected one pre-route checkpoint, found {states}")
        options = f"--from OpenROAD.DetailedRouting -i {states[0]}"
    return replace_once(text, "{arg_progress} src/config_merged.json",
                        f"{{arg_progress}} {options} -c OPENROAD_THREADS={threads} src/config_merged.json")


if __name__ == "__main__":
    target, stage = sys.argv[1:]
    if stage not in ("place", "route"):
        raise ValueError(stage)
    if target == "action":
        path = Path(".tt-gds/action.yml")
        path.write_text(prepare_action(path.read_text(), stage))
    elif target == "tools":
        path = Path("tt/project.py")
        source = prepare_tools(path.read_text(), stage, len(os.sched_getaffinity(0)))
        compile(source, str(path), "exec")
        path.write_text(source)
    else:
        raise ValueError(target)

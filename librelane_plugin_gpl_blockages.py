"""
LibreLane plugin: placement blockages for global placement only
(odb_gpl_blockages.py). ``src/config.json`` lists the rectangles in
GPL_BLOCKAGES and inserts the two steps around global placement:

    "meta": {"substituting_steps": {
        "-OpenROAD.GlobalPlacementSkipIO": "Project.AddGplBlockages",
        "+Project.RestoreObstructions": "Project.DropGplBlockages"}}

The chip uses them for the strips under the two SRAMs: those strips hold
the SRAM pin chains (placed by hand), and free logic placed there routes
out around the macro and congests detailed routing.
"""
import json
import os

from librelane.config import Variable
from librelane.steps import Step
from librelane.steps.odb import OdbpyStep

HERE = os.path.dirname(os.path.abspath(__file__))

_RECTS = Variable("GPL_BLOCKAGES", list, "Placement blockages for global placement only: "
                  "[[x0, y0, x1, y1], ...] in um.", default=[])


_AS_CELLS = Variable("GPL_BLOCKAGES_AS_CELLS", bool, "Cover the rectangles with fixed placeholder instances "
                     "instead of blockages (the placer charges a blockage to every region).", default=False)


class _GplBlockages(OdbpyStep):
    mode = ""
    config_vars = [_RECTS, _AS_CELLS]

    def get_script_path(self):
        return os.path.join(HERE, "odb_gpl_blockages.py")

    def get_command(self):
        rects = [[float(v) for v in r] for r in (self.config.get("GPL_BLOCKAGES") or [])]
        return super().get_command() + ["--mode", self.mode, "--rects", json.dumps(rects),
                                         "--as-cells", "1" if self.config.get("GPL_BLOCKAGES_AS_CELLS") else "0"]


@Step.factory.register()
class AddGplBlockages(_GplBlockages):
    id = "Project.AddGplBlockages"
    name = "Add Global-Placement Blockages"
    mode = "add"


@Step.factory.register()
class DropGplBlockages(_GplBlockages):
    id = "Project.DropGplBlockages"
    name = "Drop Global-Placement Blockages"
    mode = "remove"

"""
LibreLane plugin: tile-aware placement regions for the mesh chip
(odb_mesh_regions.py; FABRIC_REORG.md step 7). ``src/config.json`` inserts
the step before global placement when MESH_REGIONS is set:

    "meta": {"substituting_steps": {"+Odb.AddRoutingObstructions": "Project.MeshRegions"}}
"""
import os

from librelane.config import Variable
from librelane.steps import Step
from librelane.steps.odb import OdbpyStep

HERE = os.path.dirname(os.path.abspath(__file__))


@Step.factory.register()
class MeshRegions(OdbpyStep):
    id = "Project.MeshRegions"
    name = "Mesh Cell Placement Regions"

    config_vars = [
        Variable("MESH_REGIONS", bool, "Create the mesh cell regions (else the step changes nothing).", default=True),
        Variable("MESH_REGION_MARGIN", float, "Channel half-width between cell regions (um).", default=4.0),
        Variable("MESH_REGION_MAX_FANOUT", int, "Largest net the cell assignment walks through.", default=24),
    ]

    def get_script_path(self):
        return os.path.join(HERE, "odb_mesh_regions.py")

    def get_command(self):
        return super().get_command() + [
            "--margin", str(self.config["MESH_REGION_MARGIN"]),
            "--max-fanout", str(self.config["MESH_REGION_MAX_FANOUT"]),
            "--enabled", "1" if self.config["MESH_REGIONS"] else "0",
        ]


@Step.factory.register()
class RestoreObstructions(OdbpyStep):
    id = "Project.RestoreObstructions"
    name = "Restore Placement Obstructions"

    config_vars = [
        Variable("MESH_REGIONS", bool, "Create the mesh cell regions (else the step changes nothing).", default=True),
        Variable("MESH_REGIONS_GPL_ONLY", bool, "Remove the mesh cell regions after global placement "
                 "(they shape global placement only).", default=False),
    ]

    def get_script_path(self):
        return os.path.join(HERE, "odb_restore_obstructions.py")

    def get_command(self):
        import json
        obs = self.config.get("FP_OBSTRUCTIONS") or []
        return super().get_command() + [
            "--obstructions", json.dumps([[float(v) for v in o] for o in obs]),
            "--enabled", "1" if self.config["MESH_REGIONS"] else "0",
            "--drop-regions", "1" if self.config["MESH_REGIONS_GPL_ONLY"] else "0",
        ]


@Step.factory.register()
class FirmManualPlacements(OdbpyStep):
    """Fix the MANUAL_GLOBAL_PLACEMENTS cells (odb_firm_placements.py) so
    detailed placement legalizes around them; inserted before
    OpenROAD.DetailedPlacement by src/config.json meta.substituting_steps."""

    id = "Project.FirmManualPlacements"
    name = "Firm Manual Placements"

    # A step sees only the variables it declares: take the declaration from
    # LibreLane's own manual placement step.
    from librelane.steps.odb import ManualGlobalPlacement as _MGP

    config_vars = _MGP.config_vars

    def get_script_path(self):
        return os.path.join(HERE, "odb_firm_placements.py")

    def get_command(self):
        import json
        return super().get_command() + [
            "--placements", json.dumps(sorted(self.config.get("MANUAL_GLOBAL_PLACEMENTS") or {})),
        ]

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
        Variable("MESH_REGION_GUIDANCE", bool,
                 "Create PE regions after GPL blockage preprocessing (false for a matched unconstrained control).",
                 default=True),
        Variable("MESH_ROWS", int, "Mesh grid row count for physical cell regions.", default=3),
        Variable("MESH_COLS", int, "Mesh grid column count for physical cell regions.", default=5),
        Variable("MESH_REGION_MARGIN", float, "Channel half-width between cell regions (um).", default=4.0),
        Variable("MESH_REGION_MAX_FANOUT", int, "Largest net the cell assignment walks through.", default=24),
        Variable("MESH_WORD_PORT_CELL", int, "Mesh PE cell hosting the CRC/word network.", default=6),
        Variable("MESH_REGION_GEOMETRY_SEARCH", bool, "Use deterministic multi-start area-aware channel geometry search.", default=False),
        Variable("MESH_REGION_ROW_FLEX_GEOMETRY", bool, "Allow independent column partitions in each physical row.", default=False),
        Variable("GPL_BLOCKAGES", list, "Global-placement blockages charged against each region.", default=[]),
    ]

    def get_script_path(self):
        return os.path.join(HERE, "odb_mesh_regions.py")

    def get_command(self):
        import json
        # Config values are Decimal instances in LibreLane's strict config
        # parser, while the helper expects ordinary JSON numeric literals.
        gpl_blockages = [
            [float(v) for v in rect]
            for rect in (self.config.get("GPL_BLOCKAGES") or [])
        ]
        command = super().get_command() + [
            "--rows", str(self.config["MESH_ROWS"]),
            "--cols", str(self.config["MESH_COLS"]),
            "--margin", str(self.config["MESH_REGION_MARGIN"]),
            "--max-fanout", str(self.config["MESH_REGION_MAX_FANOUT"]),
            "--word-port-cell", str(self.config["MESH_WORD_PORT_CELL"]),
            "--gpl-blockages", json.dumps(gpl_blockages),
            "--enabled", "1" if self.config["MESH_REGIONS"] else "0",
            "--guidance", "1" if self.config["MESH_REGION_GUIDANCE"] else "0",
            "--row-flex", "1" if self.config["MESH_REGION_ROW_FLEX_GEOMETRY"] else "0",
        ]
        if self.config["MESH_REGION_GEOMETRY_SEARCH"]:
            command.append("--geometry-search")
        return command


@Step.factory.register()
class RestoreObstructions(OdbpyStep):
    id = "Project.RestoreObstructions"
    name = "Restore Placement Obstructions"

    config_vars = [
        Variable("MESH_REGIONS", bool, "Create the mesh cell regions (else the step changes nothing).", default=True),
        Variable("MESH_REGIONS_GPL_ONLY", bool, "Remove the mesh cell regions after global placement "
                 "(they shape global placement only).", default=False),
        Variable("MESH_FP_OBSTRUCTIONS", list, "Floorplan placement keepout rectangles to restore after global placement.", default=[]),
    ]

    def get_script_path(self):
        return os.path.join(HERE, "odb_restore_obstructions.py")

    def get_command(self):
        import json
        obs = self.config.get("MESH_FP_OBSTRUCTIONS") or []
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

    config_vars = _MGP.config_vars + [
        Variable(
            "SRAM_BIST_TIE_PLACEMENTS",
            dict,
            "Post-repair placements for SRAM BIST tie cells, keyed by their recreated ODB instance names.",
            default={},
        ),
    ]

    def get_script_path(self):
        return os.path.join(HERE, "odb_firm_placements.py")

    def get_command(self):
        import json
        # Transient synthesis IDs place the BIST ties before repair. Repair
        # recreates those cells with hierarchy names, so firm only durable
        # user-specified cells here and place the recreated ties separately.
        placements = sorted(
            name for name in (self.config.get("MANUAL_GLOBAL_PLACEMENTS") or {})
            if not name.startswith("_")
        )
        tie_placements = {
            name: {"location": [float(v) for v in item["location"]]}
            for name, item in (self.config.get("SRAM_BIST_TIE_PLACEMENTS") or {}).items()
        }
        return super().get_command() + [
            "--placements", json.dumps(placements),
            "--sram-bist-tie-placements",
            json.dumps(tie_placements),
        ]

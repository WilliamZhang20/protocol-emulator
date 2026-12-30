"""
LibreLane plugin: tile-aware placement regions for the mesh chip
(odb_mesh_regions.py; FABRIC_REORG.md step 7). ``src/config.json`` inserts
the step before global placement when MESH_REGIONS is set:

    "meta": {"substituting_steps": {"+Odb.AddRoutingObstructions": "Project.MeshRegions"}}
"""
import os
from typing import Optional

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
        Variable("MESH_REGION_CELL_LIMIT", float, "A cell region's logic utilization limit (placer accounting).", default=0.85),
        Variable("MESH_REGION_CHARGE_GPL_BLOCKAGES", bool, "Charge every region the whole GPL blockage area.", default=True),
        Variable("MESH_REGION_RESERVE_TOP", float, "Core strip (um, top edge) left out of the grid for logic no cell owns.", default=0.0),
        Variable("MESH_REGION_ASSIGN", str, "Cell assignment: first (first owner wins) or vote (shared logic unconstrained).", default="first"),
        Variable("MESH_REGION_VOTE_SHARE", float, "Vote assignment: the neighbours' share a cell needs.", default=0.75),
        Variable("MESH_CLUSTERS_FILE", Optional[str], "If set, write per-cell placement clusters here and create no regions.", default=None),
        Variable("MESH_CLUSTER_SIZE", int, "Split each cell's placement cluster into connected chunks of at most this many instances (0: whole cell).", default=0),
        Variable("MESH_SEED_PLACEMENT", bool, "Seed start positions by cell slot (no regions); use with PL_SKIP_INITIAL_PLACEMENT.", default=False),
        Variable("MESH_SEED_SPREAD", float, "Fraction of its slot a seeded instance may start in.", default=0.8),
        Variable("MESH_SEED_AREA_SLOTS", bool, "Size seed slots by cell area.", default=False),
        Variable("MESH_SEED_SWITCHES", bool, "Seed each GRID12 switch within its PE slot (with MESH_SEED_PLACEMENT).", default=False),
        Variable("MESH_SEED_SWITCH_UTIL", float, "Utilization that sizes a switch's seed box.", default=0.6),
        Variable("MESH_SEED_SWITCH_ANCHOR", str, "Switch cells held FIRM at their junction through global placement: none, seq or all.", default="none"),
        Variable("MESH_SEED_ZONES", str, "JSON list of seed zones {name, match, box [x0, y0, x1, y1] um, anchor} for logic outside the PE grid (with MESH_SEED_PLACEMENT).", default="[]"),
        Variable("MESH_SEED_PE_INSET", str, "JSON with bottom and left0 margins, bottom_x bounds for bottom-row guides in um, plus temporary sequential anchors per PE.", default="{}"),
        Variable("MESH_REGION_MAX_FANOUT", int, "Largest net the cell assignment walks through.", default=24),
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
            "--cell-limit", str(self.config["MESH_REGION_CELL_LIMIT"]),
            "--charge-gpl-blockages", "1" if self.config["MESH_REGION_CHARGE_GPL_BLOCKAGES"] else "0",
            "--reserve-top", str(self.config["MESH_REGION_RESERVE_TOP"]),
            "--assign", self.config["MESH_REGION_ASSIGN"],
            "--vote-share", str(self.config["MESH_REGION_VOTE_SHARE"]),
            "--clusters-out", self.config["MESH_CLUSTERS_FILE"] or "",
            "--cluster-size", str(self.config["MESH_CLUSTER_SIZE"]),
            "--seed", "1" if self.config["MESH_SEED_PLACEMENT"] else "0",
            "--seed-spread", str(self.config["MESH_SEED_SPREAD"]),
            "--seed-area-slots", "1" if self.config["MESH_SEED_AREA_SLOTS"] else "0",
            "--seed-switches", "1" if self.config["MESH_SEED_SWITCHES"] else "0",
            "--seed-switch-util", str(self.config["MESH_SEED_SWITCH_UTIL"]),
            "--seed-switch-anchor", self.config["MESH_SEED_SWITCH_ANCHOR"],
            "--seed-zones", self.config["MESH_SEED_ZONES"],
            "--seed-pe-inset", self.config["MESH_SEED_PE_INSET"],
            "--max-fanout", str(self.config["MESH_REGION_MAX_FANOUT"]),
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

    config_vars = _MGP.config_vars

    def get_script_path(self):
        return os.path.join(HERE, "odb_firm_placements.py")

    def get_command(self):
        import json
        return super().get_command() + [
            "--placements", json.dumps(sorted(self.config.get("MANUAL_GLOBAL_PLACEMENTS") or {})),
        ]


from librelane.steps.openroad import GlobalPlacement as _OpenRoadGlobalPlacement


@Step.factory.register()
class ClusteredGlobalPlacement(_OpenRoadGlobalPlacement):
    """OpenROAD.GlobalPlacement with the mesh cells' placement clusters
    (MESH_CLUSTERS_FILE, written by Project.MeshRegions) declared first:
    gpl_clusters.tcl is LibreLane's gpl.tcl plus that one source line."""
    id = "Project.ClusteredGlobalPlacement"
    name = "Global Placement (mesh cell clusters)"
    config_vars = _OpenRoadGlobalPlacement.config_vars + [
        Variable("MESH_CLUSTERS_FILE", Optional[str], "Placement clusters to declare before global placement.", default=None),
    ]

    def get_script_path(self):
        return os.path.join(HERE, "gpl_clusters.tcl")


@Step.factory.register()
class LocalResetTies(OdbpyStep):
    """Share dedicated constant reset drivers only between nearby placed sinks."""

    id = "Project.LocalResetTies"
    name = "Pair Local Inactive Reset Ties"
    config_vars = [
        Variable("LOCAL_RESET_TIE_SPAN", float, "Maximum paired reset net pin HPWL in microns.", default=12.0),
    ]

    def get_script_path(self):
        return os.path.join(HERE, "odb_local_ties.py")

    def get_command(self):
        return super().get_command() + ["--distance", str(self.config["LOCAL_RESET_TIE_SPAN"])]


@Step.factory.register()
class PruneFanout(OdbpyStep):
    """Combine short branches before legalization, clock synthesis and timing repair."""

    id = "Project.PruneFanout"
    name = "Remove Redundant Local Fanout Buffers"
    config_vars = [
        Variable("LOCAL_FANOUT_SPAN", float, "Maximum merged data net pin HPWL in microns.", default=160.0),
    ]

    def get_script_path(self):
        return os.path.join(HERE, "odb_fanout.py")

    def get_command(self):
        return super().get_command() + ["--distance", str(self.config["LOCAL_FANOUT_SPAN"])]

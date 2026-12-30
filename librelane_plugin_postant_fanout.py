"""Repair electrical loads added by global and detailed antenna routing."""
from pathlib import Path

from librelane.steps import Step
from librelane.steps.openroad import DetailedRouting, RepairDesignPostGRT, ResizerTimingPostCTS


@Step.factory.register()
class PostAntennaDesignRepair(RepairDesignPostGRT):
    """Re-run generic design repair after antenna diodes add net loads."""

    id = "Project.PostAntennaDesignRepair"
    name = "Post-Antenna Design Repair"


@Step.factory.register()
class LateRepair(RepairDesignPostGRT):
    """Repair the fanout added by detailed routing and clear stale wires."""

    id = "Project.LateRepair"
    name = "Repair Detailed Route Loads"

    def get_script_path(self):
        return str(Path(__file__).resolve().with_name("repair_route_loads.tcl"))


@Step.factory.register()
class LateRoute(DetailedRouting):
    """Reconnect the changed nets with the existing clock routing rule."""

    id = "Project.LateRoute"
    name = "Route Repaired Nets"

    def prepare_env(self, *args, **kwargs):
        env = super().prepare_env(*args, **kwargs)
        # The database already contains ROOT_CLK. Keep DRT_ASSIGN_NDR active
        # while skipping a second create_ndr for the same rule.
        env.pop("NON_DEFAULT_RULES", None)
        return env


@Step.factory.register()
class CompactHoldCells(ResizerTimingPostCTS):
    """Use smaller delay cells where all timing corners have headroom."""

    id = "Project.CompactHoldCells"
    name = "Compact Post-CTS Hold Cells"

    def get_script_path(self):
        return str(Path(__file__).resolve().with_name("compact_hold.tcl"))

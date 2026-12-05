"""Generic post-antenna design-rule repair for P10 fanout experiment."""
from librelane.steps import Step
from librelane.steps.openroad import RepairDesignPostGRT


@Step.factory.register()
class PostAntennaDesignRepair(RepairDesignPostGRT):
    """Re-run generic design repair after antenna diodes add net loads."""

    id = "Project.PostAntennaDesignRepair"
    name = "Post-Antenna Design Repair"

# Exploratory late-stage row-flex capacity screen 3016371

The exact CRC11 16-active source ran `Project.MeshRegions` after
`Odb.ApplyDEFTemplate`. The helper reported 24 um channels, estimated worst
cell utilization 0.82 and outside utilization 0.81 (limits 0.85). This result
is exploratory and is not a valid physical-flow capacity pass: at this late
stage, the helper removed the GPL blockage rectangles added earlier in the
flow. The subsequent full PNR `3016375` confirms the problem: global placement
ran without those blockages and `Project.DropGplBlockages` then failed because
the rectangles were already gone.

The next preflight restores `Project.MeshRegions` before GPL blockages are
inserted. Do not use this report to approve PNR geometry.

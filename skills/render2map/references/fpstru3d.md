# FP Stru3D adapter

Input: `<root>/<scene>/rgb_td/rgb_td_mirror.png`.
Output: `<scene>/floorplan_symbolic/floorplan_symbolic.png` and `.json`.
Only the designated overhead RGB supplies geometry to the generator. With
user-authorized semantic cross-checking, inspect `<scene>/rgb/*.png` for room
names; do not feed indoor views to the generator.

## Excluded camera metadata

For this FP Stru3D export, `camera_plan/` has been identified as unreliable.
Do not read or use it for metric calibration, camera selection, semantic
registration, scale, projection, height correction, or room dimensions.
Internal consistency of its numbers cannot establish accuracy. The former
`fpstru3d_plane` helper method is disabled and rejects legacy evidence.

Metric annotations are disabled for all datasets, including FP Stru3D. Keep
room/zone names only. Record `metrics.status: disabled`, the output-policy reason,
and `dimensions: []`. Do not inspect calibration or seek an alternative scale.
Earlier camera-derived measurements are withdrawn and must not be reused.

The inspected local collection has 3,001 inputs, all 896 × 896. No independent
calibration has been established for these exports. This is an observation
about this export, not a universal claim about Structured3D source annotations.
The `floorplan` directory contains prior stylized plans; it is not a room-label
ground truth source and its canvas/projection differs from the overhead RGB.

Identify room names visually and record the evidence, leaving ambiguous uses
unresolved. Original semantic annotations can be used if the user extends the
evidence scope. No color-to-room mapping is assumed from old floorplan images.

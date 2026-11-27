# TDHM3D and RealSee3D adapters

Both use `<scene>/rgb_td/rgb_td.png`. Do not flip the input or require a mirror
filename. Outputs remain `<scene>/floorplan_symbolic/`.

Metric annotations are disabled across all datasets: no measurements, units,
area labels, scale bars, dimension lines or ticks. Do not read scale fields or
render logs for this purpose. Set `metrics.status: disabled` and `dimensions: []`.

For TDHM3D, available indoor RGB views can verify ambiguous room functions.
Camera positions in this dataset's own metadata may help select relevant views,
if their visual correspondence is checked. This does not authorize using FP
Stru3D camera_plan, which is excluded as unreliable. Perspective indoor views
are semantic evidence only, never generation geometry references.

Treat RealSee3D `real_world_data/scene_*` and `synthetic_data/synthetic_scene_*`
as separate validation groups. Available panoramas may support room semantics.
These exports are height-cut point-cloud renders. Missing points, streaks and
window leakage are not architectural openings. Synthetic clouds may also be
incomplete. Preserve known geometry and leave unsupported room functions or
objects unresolved rather than inventing a plausible apartment. Never borrow
rooms from another floor or infer hidden partitions from missing scan points.

Validate source hashes and image size, room names, openings/topology, fixtures,
furniture, the absence of metric annotations and the absence of small print.
A successful PNG save is not a fidelity pass. Keep failures as candidates.

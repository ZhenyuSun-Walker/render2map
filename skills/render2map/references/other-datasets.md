# TDHM3D and RealSee3D adapters

Both use `<scene>/rgb_td/rgb_td.png`; do not require a `mirror` filename or
flip the input. Default outputs remain `<scene>/floorplan_symbolic/`.

## TDHM3D

Read `camera_plan/camera_params_plan.json`. Unlike FP Stru3D, it uses
`floor_mapping.ortho_mapping.meters_per_pixel` and an orthographic mapping.
The helper checks reciprocal `scale`, resolution, and all camera correspondences:

```
u = pixel_u_min + (obj_x - obj_x_min) * scale
v = pixel_v_min + (obj_y_max - obj_y) * scale
```

After checking RGB registration, image distance times `meters_per_pixel` gives
metric length. Do not apply camera-height correction. Floor height describes a
vertical extent, not a horizontal room dimension. A scan may include detached
points, missing walls, stairs and multiple floors. Inspect the actual floor input;
never fill holes by borrowing a room from another floor.

## RealSee3D real-world and synthetic

Treat `real_world_data/scene_*` and `synthetic_data/synthetic_scene_*` as separate
validation groups. Read the adjacent `rgb_td/render.log`. An explicit final record
such as `4096 x 4096 pixels, 0.00364432 m/pixel` supplies raster scale. Match its
resolution to the PNG, verify it belongs to the same render, and inspect for later
resampling/cropping. Pending filenames in a log may be intermediate saves; report
that provenance limitation when the final-file relationship is not fully known.
Use the last completed scale record; do not derive scale from the panorama lens.

These exports are height-cut point-cloud orthographic renders. Floor/ceiling
estimates and cut heights in the log do not license inventing hidden walls or
fixtures. Real-world point holes, streaks and window leakage are not architectural
openings. Synthetic point clouds can also be incomplete. Preserve known geometry;
keep unsupported rooms/objects unresolved rather than supplying a plausible house.

## Evidence contract

For a traced orthographic dimension, set `method: orthographic`,
`calibration_kind: tdhm3d` or `realsee`, `metadata_path`, `endpoints_px`,
`registration_evidence`, `value_m`, `approximate: true`, and `label: "≈N.N m"`.
The helper independently calculates the value; the visual registration assertion
still requires human/agent inspection. Other datasets must provide their own
verified calibration rather than using one of these adapters by resemblance.

```
python scripts/render2map.py audit --dataset tdhm3d --root /data/TD_HM3D --out /tmp/hm3d-audit.json
python scripts/render2map.py audit --dataset realsee --root /data/RealSee3D/real_world_data --out /tmp/real-audit.json
python scripts/render2map.py audit --dataset realsee --root /data/RealSee3D/synthetic_data --out /tmp/synthetic-audit.json
```

Validate each group separately: source hashes and size, visual room names and
their confidence, openings/topology, fixture and furniture fidelity, sparse metric
annotations, and absence of small print. A successful PNG save is not a fidelity
pass. Keep failing results as candidates and report the failures.

# FP Stru3D adapter

Input: `<root>/<scene>/rgb_td/rgb_td_mirror.png`.
Output: `<scene>/floorplan_symbolic/floorplan_symbolic.png` and `.json`.
Metadata: `<scene>/camera_plan/camera_params_plan.json`.
Only `rgb_td_mirror.png` supplies geometry to the generator. With user-authorized
semantic cross-checking, use `<scene>/rgb/<camera_id>.png` to verify room names.
Locate the relevant cameras through `cameras[].position_plan`; do not feed those
indoor images to the image generator. Keep their role in the provenance explicit.

The inspected local collection has 3,001 inputs, all 896 × 896. All camera JSONs
have `scene_id`, `scene_mapping`, and `cameras`; none has room semantic labels.
These are observations about this export, not assumptions about future datasets.
The `floorplan` directory contains prior stylized plans; it is not a room-label
ground truth source and its canvas/projection differs from the overhead RGB.

`scene_mapping` declares `resolution`, `center_mm`, `cam_height_mm`,
`scale_pixels_per_mm`, `mm_per_pixel`, `z_range_mm`, offsets and projected bounds.
The image is perspective affected. Do not multiply arbitrary roof/furniture
pixels by the ground-plane `mm_per_pixel`.

For the inspected camera records, with `R=resolution`, `s=scale_pixels_per_mm`,
`h=cam_height_mm`, and `(cx,cy)=center_mm`, the mapping is:

```
u = R/2 - (x-cx) * s * h/(h-z)
v = R/2 + (y-cy) * s * h/(h-z)
```

Check this against each camera's `original_world_coords` and `position_plan`
before using it. `projection_check` in the helper performs this consistency
check. This verifies the JSON's internal convention, not its registration with
every RGB export: inspect image orientation and matching landmarks separately.
Do not apply another horizontal flip because the input filename says mirror.

For two image points on a verified common horizontal plane at `z`:

```
length_m = pixel_distance * mm_per_pixel * (h-z)/h / 1000
```

A wall-top trace can use `z_range_mm.max` only if the visible top edges actually
belong to that common height. A global z maximum does not by itself prove this.
Save the selected endpoints, the plane-height assumption, and its evidence.
Image tracing with uncertain wall thickness/endpoints is approximate, rounded
to 0.1 m and prefixed `≈`. Never relabel an outside extent as an interior clear
width. If the common plane cannot be established, omit the measurement and
explain that the available metric metadata is not usable for that trace.

The helper deliberately does not infer room labels or trace walls automatically.
Inspect the designated overhead RGB, cross-checking room names with indoor RGB
when authorized. Record names as visual identification and
leave ambiguous uses unresolved. Use original semantic annotations only if the
user explicitly extends the evidence scope. No color-to-room mapping is assumed
from the old floorplan images.

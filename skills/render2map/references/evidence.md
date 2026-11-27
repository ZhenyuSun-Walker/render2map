# Normalized evidence and review

Coordinates are `[x,y]` in source pixels, origin at top left; they must remain
inside the canvas. One evidence file per scene, schema version 1:

```json
{
  "schema_version": 1,
  "rooms": [
    {"id": "r1", "name": "Bedroom", "label_xy": [300, 450],
     "basis": "visual_verified", "sources": ["rgb_td/rgb_td_mirror.png"],
     "evidence": "A bed and bedside furniture are visible inside this room."}
  ],
  "metrics": {"status": "absent", "reason": "No calibration in this dataset."},
  "dimensions": [],
  "geometry_notes": "Retain the diagonal partition and the open connection.",
  "unresolved": []
}
```

Room `basis`: `dataset_annotation`, `user_confirmed`, `visual_verified`, or
`unresolved`. `visual_verified` means reviewed visual identification, never
dataset ground truth. Record all unresolved regions, including unlabeled ones.
`metrics.status`: `available`, `absent`, or `unusable`. Supply a reason for the
latter two; `available` requires at least one verified dimension.

Each dimension has `id`, `label`, `value_m`, `approximate`, `kind` (such as
`outside_width`), `endpoints_px`, and `evidence`. For exact geometry use
`method: source_geometry` and document source path, units and calculation in
`evidence`. For FP Stru3D image tracing use `method: fpstru3d_plane`,
`metadata_path`, `plane_z_mm`, and `plane_evidence`; the helper calculates the
value independently, checks the declared value/label, and requires approximation.
For TDHM3D/RealSee3D traced dimensions use `method: orthographic`,
`calibration_kind`, `metadata_path`, and `registration_evidence`; see
[other-datasets.md](other-datasets.md). For other datasets calculate from their own
verified calibration and use `source_geometry`; never inherit FP Stru3D projection.

Optional `anchors_px` lists architectural anchor coordinates and their meanings;
include them in `geometry_notes` if generated guidance needs them. Labels may be
shifted within the same region for readability, but geometry cannot be moved.

After visually inspecting the generated candidate, write:

```json
{
  "reviewer": "Codex visual comparison",
  "checks": {
    "geometry": true,
    "openings_connectivity": true,
    "fixtures_furniture": true,
    "room_labels": true,
    "dimensions": true,
    "style": true
  },
  "notes": ["Describe the actual comparison, defects, and unresolved evidence."]
}
```

Only mark checks true after inspection. Dimensions with absent/unusable metric
evidence pass only if the output contains no fabricated dimension text.
No automatic image check establishes exact topology or correct room semantics.
Finalization rejects unresolved names and failed reviews unless `--draft` is
selected. Drafts carry status `candidate_needs_review` and are not training-ready.

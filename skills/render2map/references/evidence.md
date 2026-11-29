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
  "metrics": {"status": "disabled", "reason": "No metric annotations for any dataset."},
  "dimensions": [],
  "geometry_notes": "Retain the diagonal partition and the open connection.",
  "unresolved": []
}
```

Room `basis`: `dataset_annotation`, `user_confirmed`, `visual_verified`, or
`unresolved`. `visual_verified` means reviewed visual identification, never
dataset ground truth. Record all unresolved regions, including unlabeled ones.
When a region's function cannot be confirmed, explicitly set `name: null` and
provide `label_omission_reason`; its label coordinate may be absent. Preserve
the region in the inventory, but draw no Room/Unknown placeholder. In that case
the evidence basis can describe the observed region without asserting a room
function. Omission alone does not fail room-label review or establish ground
truth. Structural uncertainty remains a separate review concern.
Use `metrics.status: disabled` and a reason, with `dimensions: []` for every
dataset. Metric annotation is outside this skill's output contract, regardless
of calibration availability. The helper rejects nonempty dimensions and legacy
`available` metric evidence. Legacy `absent`/`unusable` records without dimensions
can still be read; new records should use `disabled`.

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

Only mark checks true after inspection. The `dimensions` review check means absence of metric annotations: it passes only if the output contains no measurement text or dimension lines, ticks, units, area labels or scale bars.
No automatic image check establishes exact topology or correct room semantics.
Finalization rejects unresolved names and failed reviews unless `--draft` is
selected. Drafts carry status `candidate_needs_review` and are not training-ready.

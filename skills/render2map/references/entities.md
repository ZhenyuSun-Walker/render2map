# Entity and relationship workflow

Use this workflow when geometry, topology, entity identity or editability matters.
The deliverable image is PNG only. The JSON graph is internal evidence and the
editable source; no SVG file is produced. Python 3.9+ and Pillow are sufficient.

## Extract before drawing

Inspect the designated overhead at full size and zoom ambiguous regions. Record
observed wall junctions and footprints in source pixels, origin top-left. Keep
the original canvas, orientation and handedness. Mark the source occupied bounds
and distinctive diagonal/bay-wall anchors for subsequent visual comparison.
Do not regularize a source into a standard apartment. Use indoor views only to
identify room/object categories, never to locate their geometry. FP camera_plan
remains excluded. Trace from RGB, not from a previous generated floorplan.

Inventory every visible space and significant fixture/furniture item. Give each
physical entity one stable id. Keep a wall junction as one shared vertex; split
walls at T junctions. Room polygons reference those same vertices. Walls include
the support across doors/windows; openings remove intervals from that support.
Open functional zones use virtual boundaries and do not create rendered walls.
Uncertain object identity may use a neutral outline and an unresolved record;
never fill a bathroom with standard equipment merely because it is a bathroom.

An internally consistent graph can still be a wrong reading of the image. Review
extraction against the RGB separately from validating the graph. Source pixel
coordinates are image locations, not physical measurements. For perspective-
affected or incomplete scans, record uncertain projected edges; do not invent
hidden walls to force a complete result.

## Graph contract

Schema version 2 uses these fields:

```json
{
  "schema_version": 2,
  "coordinate_system": "source_pixels",
  "source": {"path": "/absolute/overhead.png", "sha256": "SHA256", "size": [896, 896]},
  "metrics": {"status": "disabled", "reason": "No metric annotations"},
  "dimensions": [],
  "vertices": [{"id": "v1", "xy": [100, 100]}],
  "walls": [], "spaces": [], "openings": [], "objects": [],
  "open_connections": [], "unresolved": []
}
```

This abbreviated envelope is not a complete renderable graph. Supply entities:

- Wall: `id`, `vertices: [start_id,end_id]`, `thickness` in source pixels.
  A wall inside a space triggers an envelope-review warning. An observed partial
  partition can explicitly name `internal_to: [space_id]` with
  `internal_evidence`; do not use this to silence a misdrawn room envelope.
- Space: `id`, `kind: room|zone`, `name`, `boundary` as ordered vertex ids,
  `label_xy`. A room boundary needs wall support. A zone can have open edges.
  If function is unknown, explicitly use `name: null` with a nonempty
  `label_omission_reason`; `label_xy` may be omitted. Keep its boundary, id,
  objects and connections. It renders as an unlabeled area, never Room/Unknown.
  This intentional omission does not itself fail the room-label review; geometry
  uncertainty remains independent and cannot be cleared by omitting a name.
  Labels avoid object footprints by default. If an observed fixture occupies an
  entire small space, an explicit `label_inside_objects: [object_id]` plus
  `label_placement_reason` may permit its empty interior. The exception must
  reference an object in that space and cannot obscure its outline/detail lines.
  Prefer free floor space; never move an object to create label room.
- Opening: `id`, `kind: door|passage|window`, `wall_id`, `span: [t0,t1]`
  with `0 <= t0 < t1 <= 1`, `connects: [space_id,space_id]`. `exterior`
  is allowed. The interval must lie on both declared space boundaries. Windows
  do not create traversable edges. Unknown hinge/swing is not drawn.
- Object: `id`, `kind`, `space_id`, `outline` as ordered source-pixel points.
  Preserve actual footprint and category; no default count/size/room template.
  Optional `detail_lines` contains source-pixel polylines for observed internal
  features (e.g. bed pillows, sink bowl). Every segment must stay inside the
  object's footprint. Do not fabricate decorative or fixture details.
  Optional `parent_id` declares an observed part-of relation, e.g. a sink or hob
  inside its kitchen counter. The part must remain within the parent, in the same
  space; cycles are rejected. Containers draw before their parts, and walls draw
  above both. Missing/ambiguous relations must remain unasserted.
- Open connection: `spaces: [id,id]`, `segment: [[x,y],[x,y]]` on their
  shared virtual boundary, with no blocking wall. Use this for open-plan zones.

Walls, spaces, openings, objects and open connections each require `basis`,
`sources` and `evidence`, with the same basis values as references/evidence.md.
Use clear source references and identify the visible evidence. Add unsupported
regions, missing observations and uncertainty to `unresolved`. Marking a room
name `visual_verified` is visual judgment, not ground truth. Unknown scale is
irrelevant; metric annotations are always disabled.

## Check, draw, inspect, revise

```bash
python scripts/scene_graph.py validate --graph /work/scene.graph.json
python scripts/scene_graph.py render --graph /work/scene.graph.json --output-dir /work/iteration-1
python scripts/scene_graph.py overlay --graph /work/scene.graph.json --out /work/source-overlay.png
python scripts/scene_graph.py layout-labels --graph /work/scene.graph.json --out /work/label-layout.graph.json
python scripts/scene_graph.py query --graph /work/scene.graph.json --start entry --end bedroom
python scripts/scene_graph.py compare --graph /work/scene.graph.json --proposal /work/revised.graph.json
python scripts/scene_graph.py edit --graph /work/scene.graph.json --patch /work/patch.json --out /work/revised.graph.json
```

`render` draws directly in the source coordinate frame with an identity transform;
there is no fitting, normalization, rotation, padding or generated restyling.
It writes `floorplan_symbolic.png`, an internal `.graph.json`, and provenance
`.json`. The exact source dimensions are retained. Only space names are drawn
as text. No captions, dimensions or unsupported door swings are introduced.
Pass `--font` for a TrueType font appropriate to the label language.
Use `--label-font-px` to choose a readable source-pixel font size for compact
plans without enlarging the plan. Typography is recorded in provenance.
Object, glyph and window detail strokes scale with the canvas (1px at 896,
5px at 4096); centerline/footprint coordinates remain unchanged. This avoids
nearly invisible detail when a large PNG is displayed at normal viewing size.
`layout-labels` searches free positions inside each owning space using the same
collision rules as rendering. It only changes label_xy, never walls, openings,
objects, categories or the canvas. Review its diff and output; failure means
there is no tested fit at that font size, not permission to move an entity.
The overlay colors wall/junction evidence red, object outlines blue,
door/passage intervals green, windows cyan and open-zone links yellow. It is a
debug image, not the symbolic floorplan. Query results expose provisional status;
even an internally certain path is only a consequence of the supplied graph.

Observed detail_lines can make categories readable without moving footprints.
Optional `glyph` gives a conventional bed/sink/toilet/bathtub/shower/sofa/chair/
cooktop symbol inside an inspected four-corner `frame` in source pixels. It needs
`name`, `basis` (verified visual/user/annotation), `sources`, and `evidence`.
Directional glyphs require `head_edge: 0..3` and `orientation_evidence`; the frame
is cyclically ordered, with that edge at the observed head/back. Unknown object
identity or orientation must stay a neutral outline, not a plausible symbol.

An optional bed `pillow_count: 0..2`, required sink `basin_count: 1..2`, optional
shower `drain_uv`, and optional cooktop `burner_centers_uv` must reflect observed
counts/positions. UV values describe only the glyph's internal frame and are
never physical units or image text. No boilerplate four-burner stove, two-basin
sink, bathtub or extra furniture may be introduced from the room type. Glyphs
add internal notation, never new entities. Validation confines every stroke to
the existing footprint, and label layout uses these strokes as obstacles.

## Perception and relationship audit

For each ambiguous object, inspect a bounded raw crop before choosing its kind.
List the positive cues (bowl/drum/burners, bed cover/pillows, frame/hinge/jambs)
and alternatives in its evidence. A plain white patch establishes neither an
appliance nor plumbing; compare it with door leaves, vertical faces and scan
holes. Preserve a neutral/omitted interpretation if distinguishing cues are
absent. Authorized panoramas can verify identity, never projected placement.
Long straight edges also belong to counters, cabinets and planters. Before
classifying them as structural walls, check their owning entity and available
semantic evidence for height/role. A furniture edge plus the same wall is a
possible double interpretation, not two independent observations.
For each space, inspect whether a traced wall lies inside its envelope rather
than on its boundary. Do not use `kind: zone` to bypass that contradiction.

Inspect source/result side-by-side at the same pixel coordinates and overlay
the graph on the RGB for extraction review. Check the occupied bounds, wall
junctions, each opening, room adjacency versus accessibility, object identity,
count and position, and room labels. A correct PNG size is insufficient. Store
actual findings with source/graph/output hashes; don't claim automatic source
fidelity from a graph validator pass. `rendered_needs_source_review` is the
default status, not acceptance and not a training ground-truth assertion.

Use `review --output-dir /work/iteration-1 --review /work/review.json` to record
an actual source comparison. The review requires `input_sha256`, `graph_sha256`,
`output_sha256` matching the current files, `reviewer`, nonempty `notes`, and the
six booleans from references/evidence.md. Acceptance requires all six true and
no unresolved graph evidence. This records reviewer assertions; the program
cannot independently prove those assertions. User approval remains separate.
Review history is preserved. New images or graph edits invalidate old reviews.

Revise the graph rather than repainting the image. An edit is a JSON array such
as `[{"group":"vertices","id":"v1","field":"xy","value":[102,100]}]`.
Shared references propagate the change; validation rejects invalid results.
Use `compare` to check for unrelated entity edits. Render each iteration into a
new directory. Allow at most two repairs for the same defect. If evidence stays
insufficient, retain the unresolved state and report the limitation. Do not
silently omit difficult rooms or introduce a scene-specific whitelist.

Use small regression batches across FP Stru3D, TDHM3D and both RealSee groups
before increasing scope. Count extraction/source-review passes separately from
graph consistency, PNG rendering and user approval. Preserve existing outputs
and prior evidence. Bulk generation remains subject to the user's scope.

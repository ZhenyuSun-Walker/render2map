---
name: render2map
description: Convert indoor overhead RGB into labeled symbolic PNG floorplans using source-bound entities, geometry and connectivity checks, and evidence-backed room names. Use for individual scenes or indoor datasets with geometry-preserving review and revision.
---

# Render to symbolic floorplan

## Source-bound entities first

When accuracy or robustness matters, use [references/entities.md](references/entities.md)
and `scripts/scene_graph.py`. Extract walls, openings, spaces and significant
fixtures/furniture into a source-pixel entity graph, validate their relationships,
then compile a PNG directly from those coordinates. The internal graph supports
queries and edits; the image deliverable is PNG only. Do not produce SVG files.
Keep this graph as an inspected hypothesis, not automatically proven geometry.
Visually check source correspondence independently and revise specific entities.

Use generative restyling below only when requested. If graph extraction cannot
be verified, retain uncertainty and report the limitation. Generative restyling
can move entities despite prompts;
do not treat image dimensions or a graph-consistency pass as proof of raster
fidelity. Never silently return to unconstrained generation after a graph failure.

Use the RGB image as the spatial source and `assets/style-reference.png` only
as a graphic reference: white background, strong black walls, fine gray fixture
and furniture symbols, restrained warm-gray fills, clear room names. Never copy
the reference apartment's layout, labels, furniture, or measurements.

The image may contain only room/zone names. For every dataset, omit metric
measurements, area values, units, scale bars, dimension lines, ticks and arrows.
Do not add footnotes, corner captions, explanatory small print, disclaimers,
titles, provenance, or confidence notes (including "Approx. outer dimensions").
Keep evidence, uncertainty, and review notes in the companion
JSON only. Do not add measurement annotations even when calibration is available.

## Evidence before generation

Inspect the entire RGB image and its dimensions. Inventory every enclosed room
and open functional zone, walls, openings, fixtures, and furniture. Preserve
orientation, handedness, framing, footprint, diagonal walls, room adjacency,
open-plan connections, and object categories/positions. Flatten vertical faces
without turning visible side faces into additional rooms. Do not fabricate a
door swing when its hinge and direction are unknown.

For FP Stru3D, read [references/fpstru3d.md](references/fpstru3d.md).
For TDHM3D and RealSee3D real-world/synthetic exports, read
[references/other-datasets.md](references/other-datasets.md).
Use [references/evidence.md](references/evidence.md) for the normalized evidence
contract across datasets. Never assume FP Stru3D's projection or units elsewhere.

Use the user-designated overhead RGB as the sole visual geometry source for
entity extraction and optional image generation. For FP Stru3D this is
`rgb_td/rgb_td_mirror.png`. The style reference
supplies appearance only. FP Stru3D `camera_plan` is excluded as unreliable;
do not read or use it. Scale metadata is unnecessary for this workflow. When the user
allows semantic cross-checking, inspect available indoor RGB views solely to
verify room names; record those sources and do not pass them as generation
references or transfer their perspective/geometry into the output. Respect any
user restriction to overhead-only identification. Do not substitute old plans.
Inventory common image extensions (`.png`, `.jpg`, `.jpeg`, `.webp`) before
concluding that indoor evidence is unavailable. A zero PNG count does not mean
zero views. Check visible jambs and thresholds in raw overhead crops before
marking openings unresolved; a rendered graph gap alone is not evidence.

Room names require evidence. Use explicit user labels when supplied; otherwise
identify rooms visually from the designated overhead image, cross-checking
ambiguous names with indoor views when allowed. Record the provenance
for each label. Furniture alone is not
proof of a room type; a bed-shaped sofa must not turn a living room into a bedroom.
For noisy scans, inventory distinct fixtures before drawing symbols. Scan ghosts
must not become duplicate toilets or chairs, and a wet room is not permission to
add a standard bathtub/vanity set. Authorized indoor cross-checks can confirm
categories/counts; the overhead RGB remains the authority for their placement.
Label open zones independently when supported, without adding partitions.
Use readable, evidence-backed room names (e.g. Bedroom, Kitchen, Dining, Shower,
Living room, Balcony); use the user's language when specified. For an area with
an unconfirmed function, retain its geometry but use `name: null` with a
`label_omission_reason` and draw no label. Do not print Room, Unknown or a guessed
function as a substitute. Name omission is allowed and is not itself a failed
room-label check. Review its walls/openings independently. Keep uncertainty in
companion data and never call inferred labels ground truth.

Metric annotations are disabled for all datasets. Use `metrics.status: disabled`,
a reason, and `dimensions: []` in the companion evidence. The helper rejects
nonempty dimensions and never reads calibration during audit. Room numbers
(e.g. Bedroom 1) are names, not measurements. Do not infer scale from furniture.

## Legacy image-generation helpers

Python 3.9+ and Pillow are required for the helper. Paths are explicit; the helper
does not make network calls or generate images itself.

```bash
python scripts/render2map.py audit --root /path/to/FP_Stru3d --out /path/to/audit.json
python scripts/render2map.py prepare --input /path/to/scene/rgb_td/rgb_td_mirror.png \
  --evidence /path/to/evidence.json --work-dir /path/to/work/scene
```

`audit --dataset fpstru3d|tdhm3d|realsee|generic` discovers matching scenes without reading calibration or guessing
room names. `prepare` validates the evidence and writes a generation prompt and
job manifest. For other datasets pass `audit --dataset generic --pattern '*/overhead.png'` and adapt
semantic evidence separately. Never use a scene whitelist embedded in this skill.

## Optional generative restyling

Use the available built-in image-generation/edit tool with the inspected RGB as
the edit target and the style image as a secondary reference. Read the prepared
prompt. Request the exact source width and height. Supplement with the evidence,
especially label placement and geometry anchors. Include source occupied bounds
and a few wall-junction coordinates when framing drifts. Treat them as pixel
constraints, never physical measurements. Explicitly state fixture counts and
known absences in geometry_notes when standard-room templates would add objects. Use one scene per call. Do not
substitute a thresholded RGB, recolored old plan, or generic vector apartment.
If another backend is explicitly requested, preserve the same evidence and QA
contract. Do not silently switch to a paid API or claim the helper is a generator.

Inspect the result alongside the source, checking footprint, wall junctions,
openings/connectivity, fixtures/furniture, every required room name, spelling,
label placement, absence of measurement annotations, and style, including the absence
of any footnote or corner small print. Record actual checks in
`review.json`; booleans are reviewer assertions, not machine-proven geometry.
Retry at most twice for a specific visible defect. Keep failed candidates and
their reasons; do not promote them or repeat a failed batch indefinitely.
For a local correction, the existing candidate can be the edit target with the
original overhead RGB retained as geometry reference. Check the full output again
because a small correction can also change unrelated rooms or furniture.

```bash
python scripts/render2map.py finalize --job /path/to/work/scene/job.json \
  --candidate /path/to/generated.png --review /path/to/review.json
```

Finalization enforces source hash, all required review checks, source dimensions,
and a matching aspect ratio. Uniform resizing of the whole generated canvas is
allowed; cropping, padding, stretching, rotating, and mirroring are not. It saves
`<scene>/floorplan_symbolic/floorplan_symbolic.png` and provenance JSON by default.
Use `prepare --output-dir` for another dataset layout. Existing outputs are never
silently overwritten. An incomplete candidate can be saved with `--draft` as
`floorplan_symbolic.candidate.png`, with its failed checks and limitations.

For batches, inspect a representative pilot, then continue through the authorized
scope with per-scene QA and resumable outputs. Count accepted, candidate, failed,
and pending scenes separately. A prepared prompt is not a generated result.
Check destination writability before generation; if unavailable, stage outputs
and report their real location. Preserve all original data.

When user review is requested, deliver a source/result comparison and per-scene
checks with unresolved items. Keep Codex review separate from user review and
leave user review pending until an actual response arrives. Never count readable
labels, successful generation, or a saved image as a full fidelity pass. Inspect
ceiling lights and scan streaks carefully: neither establishes a table, bathtub,
wall or opening. Unknown functions are left unlabeled, with geometry preserved.
Report semantic, geometry and style checks separately.

For direct user feedback, use [references/review.md](references/review.md) and
`scripts/review_server.py`. Provide one-click approval/rejection with durable
server receipts and restore prior decisions after refresh. Do not require JSON
export/import when the user requests direct submission. Keep user decisions
bound to the reviewed image version and separate from automatic promotion.

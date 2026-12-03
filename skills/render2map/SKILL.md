---
name: render2map
description: Convert overhead RGB renders or indoor scans into reference-styled symbolic floorplans with evidence-backed room names. Use for single scenes or paired indoor datasets while preserving visible geometry and saving per-scene PNGs.
---

# Render to symbolic floorplan

Use the designated overhead RGB as the geometry source and
`assets/style-reference.png` for appearance only: white background, black walls,
fine gray furniture/fixture outlines, restrained warm-gray fills and room names.
Never copy the reference apartment's layout or names. Deliver PNG, not SVG.

## Inputs and labels

FP Stru3D uses `rgb_td/rgb_td_mirror.png`; TDHM3D and RealSee3D normally use
`rgb_td/rgb_td.png`. FP `camera_plan` is unreliable and prohibited. Do not seek
calibration or infer physical dimensions. Consult the relevant dataset reference
only for an unfamiliar export: [FP Stru3D](references/fpstru3d.md) or
[other datasets](references/other-datasets.md).

Inspect the full overhead. Preserve orientation, framing, footprint, partitions,
openings, open-plan connections and observed furniture/fixtures. Flatten visible
vertical faces rather than treating them as extra rooms. Do not invent standard
bathroom equipment, furniture, openings or door swings. Indoor views may verify
semantics when authorized; they must not supply geometry to generation.

Name only supported room functions. Use "Living room" in full, not "Living",
when the living-room label is supported. Leave uncertain areas unlabeled while
retaining their geometry and contents; never substitute Room, Unknown or Unlabeled.
The evidence `rooms` list contains supported labels only. If none are supported,
use `rooms: []` with `label_omission_reason`; still generate the full floorplan.
Room-label review means supported names are correct and unsupported names absent.
Visual identification is not dataset ground truth.

## Prepare, generate, inspect, save

Use Python/Pillow and `scripts/render2map.py`; the helper never generates images
or calls a network API. The evidence schema and review fields are in
[references/evidence.md](references/evidence.md). Read instructions once; reuse
provided schemas and commands instead of repeatedly reading files, help or source.
Batch jobs may supply those instructions and fixed command wrappers directly.

1. Write compact evidence: supported names and label positions, disabled metrics,
   geometry notes and actual uncertainties. Do not extract an exhaustive entity graph.
2. Run `prepare --input INPUT --evidence EVIDENCE --work-dir WORK`; use
   `--output-dir OUTPUT` when necessary. Read its prepared generation prompt.
3. Use built-in image generation/edit with the inspected overhead as edit target
   and the style image as style reference. Inputs already visible in context do
   not need a duplicate image read. Request the source dimensions. Never substitute
   thresholding, recoloring, a generic apartment, or an unrequested paid API.
4. Compare the result with the overhead for layout, openings, furniture, supported
   names and style. Inspect targeted crops or authorized indoor views only when
   they resolve a specific ambiguity. Record honest review checks and brief notes.
5. Run `finalize --job JOB --candidate IMAGE --review REVIEW --allow-approximate`
   for dataset style conversion. Minor footprint shifts, local perspective remnants
   and furniture simplification do not block delivery. Keep failed fidelity checks
   and uncertainty in the record; name omission alone is not a failure. Room-label
   and no-measurement checks must pass. Use `--draft` if delivery checks fail.

Text on the PNG is restricted to supported room/zone names. No measurements,
units, areas, scale bars, dimension lines, ticks/arrows, titles, legends, captions,
footnotes, corner small print, confidence notes or disclaimers. Always use
`metrics.status: disabled`, a reason, and `dimensions: []` in evidence.

Repair a specific blocking defect at most twice. Do not repeatedly repair minor
accepted style differences. Preserve source data and existing canonical outputs.
Finalization checks source identity and canvas/aspect ratio; only uniform resize
is allowed, never crop, pad, stretch, rotate or mirror to force a fit. Save
`<scene>/floorplan_symbolic/floorplan_symbolic.png` with companion provenance.
PNG delivery, full source fidelity and user approval are separate decisions.

For batches, use resumable outputs and count delivered, failed and pending scenes
separately. User-directed intermediate-file cleanup occurs after delivery checks;
keep necessary provenance in the specified batch evidence location. If user review
is requested, present source/result pairs and leave approval pending until received.

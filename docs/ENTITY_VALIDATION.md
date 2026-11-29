# Entity workflow validation

The entity workflow addresses two demonstrated failure mechanisms in the older
generative workflow: drawing a different occupied footprint and relocating
fixtures. Codex now inspects the designated overhead, records source-pixel
entities and relationships, validates their consistency, and compiles PNG with
an identity coordinate transform. It is a visual extraction workflow, not a
trained automatic floorplan parser.

## What the checks establish

The test suite covers source identity, coordinate bounds, closed/simple room
polygons, explicit shared wall junctions, room/fixture ownership, concave-space
containment, opening-to-wall/space association, overlapping openings, and the
difference between windows and traversable links. It also exercises transactional
edits, entity-change reports, actual PNG pixels at fixed coordinates, repeatable
rendering, version-bound source review and re-audit after graph changes. The
existing metric-policy, image-helper and direct-feedback tests remain included.

No validator establishes that the initial trace matches every wall and fixture
in the RGB. Per-source overlays and independent visual comparisons are required.
Room names are visually inferred unless original annotations support them.

## Observed iteration

An independent FP Stru3D forward test exposed an over-strict label collision
rule: a label in a fixture outline's empty interior was rejected. The rule was
changed to check actually drawn strokes. The same test identified missing
uncertainty in reachability output and missing opening intervals in the overlay;
both were added. Explicit font sizing now supports compact plans without
enlarging their geometry. Failure logs and tested implementation hashes were
retained locally. Re-rendering the fixed-version FP graph produced identical
PNG bytes after the query/overlay changes.

A RealSee probe then showed that unrestricted label placement inside an empty
object outline could put a bedroom label inside a bed footprint. The default now
avoids all object footprints. A documented, explicit exception for a fixture
occupying an entire small space still cannot obscure actual strokes. The
label-layout operation searches only within the owning space and its entity
obstacles; regression tests verify that it changes label coordinates alone.
Audit also found that partial collinear wall overlap could be missed for an open
connection; that overlap is now rejected and covered by a regression test.

Source comparison also caught an oversized initial toilet outline in a TDHM3D
trace. Enlarged RGB inspection corrected the object coordinates; source evidence,
the earlier version, and the entity diff were retained. Source extraction and
rendering were reviewed separately rather than treating a valid graph as truth.

For the FP regression, the older image's dark-mark bounds were
`[254,31,643,832]` on an 896-square canvas. The entity PNG's were
`[272,109,623,789]`, consistent with inspected source silhouette anchors around
`x274..620, y111..786`, allowing for wall stroke width. This is a drawing-bound
regression observation, not a dataset-wide geometry accuracy metric.

## Current local regression scope

62 unit/integration tests passed, including the original 13 tests. Four actual
scene trials cover FP Stru3D, TDHM3D, RealSee real-world and RealSee synthetic.
Each graph validates and each PNG uses its exact source canvas dimensions. Each
source/result comparison was inspected. No trial was promoted as a full source
fidelity pass: unresolved openings/geometry remain, and the synthetic trial
includes an unresolved room function. The real-world scan has no confidently
identified doorway intervals; rendering it does not establish connectivity.

These are targeted regression trials and inspected hypotheses, not a random
sample or a ground-truth accuracy benchmark. Local output placement follows the
user's scene folder convention while provenance retains pending source review.

## Limits

Subsequent user clarification permits an uncertain area to remain unlabeled.
Explicit null names now skip text/label layout while retaining polygons, objects
and paths. Pixel-difference tests verify label-only removal; missing fields or
missing omission reasons are still rejected. Permitted omission alone does not
fail room-name review and is never asserted to be semantic ground truth.

Further TD source review also found a previously sealed left-bathroom threshold
and rechecked the five existing doorway spans against visible jambs. The indoor
view inventory was corrected to include JPEG files rather than only PNGs. These
are continued source-review corrections; releasing a software update does not
declare every source hypothesis completely fidelity-accepted.

The second source audit corrected a synthetic compartment envelope that extended
past its observed right/bottom walls and removed an unsupported appliance
interpretation of a white door-leaf-like patch. An existing internal-wall warning
would now expose the old envelope. A left threshold was traced from its jambs;
room function remains unknown. Source crops and authorized indoor semantics also
identified dining-furniture/terrace-planter edges misinterpreted as structural
walls. Those duplicate wall interpretations were removed without inventing
replacement geometry. These are specific reviewed corrections, not an automated
classifier accuracy claim.

A final independent audit accepted the observed bed-head and double-basin
directions and tested localized edits, invalid category/frame/part states and
stale-review rejection. It challenged a bathtub glyph whose white source patch
had no visible bowl cue. A bounded panorama check did not establish a bathtub;
the category and glyph were withdrawn, with its footprint retained as unresolved
furnishing. This is recorded as a failed initial classification and a corrected
candidate, not silently counted as a correct bathtub prediction.

Optional bed, basin and fixture glyphs were then added inside inspected frames.
Bed head directions and basin counts were recorded from the overhead. Sink/hob
part-of relations constrain them to the kitchen counter. Tests cover invalid
categories, unknown head orientation, stroke containment, part cycles and
parent-first/wall-last drawing order. Label layout is rechecked against the new
internal strokes. Counts, footprints, source dimensions and changes are retained
in companion records.

Large-canvas visual QA also found that one-pixel object strokes became faint in
4096-pixel PNG previews. Detail stroke widths now scale with canvas size while
their coordinates remain unchanged. An actual 4096-square PNG regression checks
both visible stroke pixels and unchanged object coordinates.

No new output is automatically accepted by its filename, graph validation,
successful rendering or user approval of another version. Uncertain openings,
projected side faces, scan gaps and omitted small furnishings remain recorded.
The compiler draws provided footprints, observed detail lines and explicitly
evidenced category glyphs; unresolved generic polygons can be visually sparse. It does not silently
invent an attractive room template to fill missing observations.

Private RGB, scene graphs, local paths and comparison images are kept with local
validation artifacts. The historical [generative pilot](VALIDATION.md) records
the previous workflow; it is not a current-state user-review ledger.

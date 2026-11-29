# render2map

A standalone Codex skill for converting indoor overhead RGB renders and scans into labeled symbolic PNG floorplans. Install it from this repository; it does not depend on a training repository or a particular dataset directory.

**Status: experimental.** The source-bound entity workflow extracts walls, openings, spaces and objects, checks their geometry/connectivity, then renders PNG in the original coordinate frame. It supports explicit queries, edits and review. Initial entity extraction remains a visual interpretation; graph consistency does not establish source fidelity. Optional generative restyling can still move entities. See [entity validation](docs/ENTITY_VALIDATION.md) and the [historical generative pilot](docs/VALIDATION.md) for actual results and limitations.

## Install in Codex

Ask Codex:

```text
Use $skill-installer to install https://github.com/ZhenyuSun-Walker/render2map/tree/main/skills/render2map
```

Or use the bundled Codex installer:

```bash
python "${CODEX_HOME:-$HOME/.codex}/skills/.system/skill-installer/scripts/install-skill-from-github.py" \
  --repo ZhenyuSun-Walker/render2map --path skills/render2map
```

The installed copy is a normal Codex skill cache. The source of truth is this remote repository, not a project-local skills folder. The skill is available on the next turn after installation.

## Use

```text
Use $render2map to convert the overhead RGB images in this dataset into symbolic floorplans.
Cross-check ambiguous room names against available indoor views. Do not add metric annotations. Save results in each scene's floorplan_symbolic directory.
```

The overhead RGB supplies entity geometry; the style reference supplies graphic appearance. Indoor RGB/panoramas may be inspected for room-name verification when authorized; they do not supply geometry. The image deliverable is PNG only. Internal graph/provenance JSON records editable entities and actual findings; no SVG is produced.

- White background, black walls, fine furniture/fixture outlines, restrained neutral fills.
- Text is restricted to room names only. No measurements, units, scale bars or dimension lines. No footnotes, captions or corner small print.
- Unconfirmed small areas retain their geometry and stay unlabeled. Explicit `name: null` records the omission; no Room/Unknown placeholder is drawn. Name omission does not waive geometric or connectivity checks.
- Room evidence, uncertainties and review results stay in companion JSON.
- Entity rendering preserves the source coordinate frame and canvas dimensions with an identity transform; it does not enlarge or recenter content.
- Entity outputs use `floorplan_symbolic.png`, with `rendered_needs_source_review` until an actual version-bound review passes. A filename is not acceptance. Legacy generative drafts may use `.candidate.png` when requested.

## Dataset adapters

| Dataset | Overhead input | Metric annotations |
| --- | --- | --- |
| FP Stru3D | `rgb_td/rgb_td_mirror.png` | Disabled |
| TDHM3D | `rgb_td/rgb_td.png` | Disabled |
| RealSee3D real-world | `rgb_td/rgb_td.png` | Disabled |
| RealSee3D synthetic | `rgb_td/rgb_td.png` | Disabled |
| Other datasets | Explicit input path | Disabled |

## Runtime and checks

Python 3.9+ and Pillow 9.1+ are required. Codex inspects the RGB and writes a source-bound graph; `scripts/scene_graph.py` checks, queries, edits, overlays and renders it as PNG. It is not an automatic pretrained vectorizer. No image API or key is required for this workflow. Optional category symbols require observed class, orientation/count evidence and an internal frame; all strokes stay within the original footprint. Uncertain objects keep neutral outlines. Part-of relationships keep sinks/hobs inside their observed counter and control drawing order; the compiler does not invent a standard furniture arrangement.

See [entity workflow](skills/render2map/references/entities.md). The older prompt/finalize helper and built-in image-generation workflow remain available for explicitly requested generative restyling.

```bash
python -m unittest discover -s skills/render2map/scripts -p 'test_*.py'
```

Raw dataset images, local paths and private scene records are not distributed in this repository. Validation outputs remain with their source datasets.

## Direct review

The optional `scripts/review_server.py` serves a local comparison page and stores
user approval, rejection and notes directly, bound to source/output hashes.
Users do not need to export files. Decisions survive refresh and server restart;
failed submissions do not advance the page. See the skill's
[review integration](skills/render2map/references/review.md) for the manifest and API.
This persists feedback for Codex to read; it does not automatically start a new
agent turn or override failed fidelity checks. The server uses Python's standard
library and listens only on localhost.

# render2map

A standalone Codex skill for converting indoor overhead RGB renders and scans into labeled symbolic floorplans. Install it from this repository; it does not depend on a training repository or a particular dataset directory.

**Status: experimental.** The workflow checks evidence and preserves failing results as candidates. Generative restyling can move walls, openings and furniture; a generated PNG is not automatically an accepted training target. See [validation](docs/VALIDATION.md) for actual results and limitations.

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
Cross-check ambiguous room names against available indoor views. Use metadata-backed dimensions
when calibration is valid. Save results in each scene's floorplan_symbolic directory.
```

The generator receives the overhead RGB and a style reference. Indoor RGB/panoramas may be inspected for room-name verification when authorized; they are not geometry references for generation.

- White background, black walls, fine furniture/fixture outlines, restrained neutral fills.
- Text is restricted to room names and necessary dimensions. No footnotes, captions or corner small print.
- Room evidence, metric calculations, uncertainties and review results stay in companion JSON.
- Input dimensions and aspect ratio are preserved. Uniform whole-canvas resampling is recorded; it does not create native detail.
- Unverified results are saved as `floorplan_symbolic.candidate.png`; reviewed results use `floorplan_symbolic.png`.

## Dataset adapters

| Dataset | Overhead input | Metric source |
| --- | --- | --- |
| FP Stru3D | `rgb_td/rgb_td_mirror.png` | No dimensions by default; camera_plan excluded as unreliable; independent evidence required |
| TDHM3D | `rgb_td/rgb_td.png` | Orthographic `meters_per_pixel` and camera correspondences |
| RealSee3D real-world | `rgb_td/rgb_td.png` | Same-render log with raster dimensions and meters/pixel |
| RealSee3D synthetic | `rgb_td/rgb_td.png` | Same-render log with raster dimensions and meters/pixel |
| Other datasets | Explicit input path | Dataset-specific verified calibration, or no dimensions |

## Runtime and checks

Use Codex's built-in image-generation tool. The included Python helper performs calibration checks, prompt preparation and reviewed output handling; it does not call an image API. Python 3.9+ and Pillow 9.1+ are required for the helper. No API key is needed for the built-in tool.

```bash
python -m unittest discover -s skills/render2map/scripts -p 'test_render2map.py'
```

Raw dataset images, local paths and private scene records are not distributed in this repository. Validation outputs remain with their source datasets.
